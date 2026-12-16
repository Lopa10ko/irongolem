import argparse
import fcntl
import json
import time
from contextlib import contextmanager
from pathlib import Path

import finalist_confirmation as confirmation
import timed
from cv_benchmark import cv_workload, fold_manifest, timed_environment, validate_evaluation, validate_starter
from cv_data import (
    BLOCKED_PROMOTIONS_DATASETS, BLOCKED_PROMOTIONS_MODE, GATED_COHORTS, GATED_MODES,
    CATALOGUE_SHA256, DIVERSITY_DATASETS, DIVERSITY_MODE, FINALIST_DATASETS, FINALIST_MODE, FINALIST_PIN_DIR,
    CROSS_RESTART_ARMS, CROSS_RESTART_DATASETS, CROSS_RESTART_MODE,
    QUALITY_GATE_DATASETS, QUALITY_GATE_MODE,
    cv_folds, load_pins, read_policy,
)
from frozen_data import FrozenSplit, digest, json_bytes
from graph_catalogue import parse_catalogue
from timed import read_json, require, write_json

CONFIRMATION_ARMS = ("existing", "diversity")
FILES = {"driver": "driver.jsonl", "worker": "worker.jsonl", "inputs": "run-inputs.json",
         "supervisor": "supervisor.json"}
SHORTLIST_RECEIPT = "shortlists.json"
FINAL_RECEIPT = "selection.json"


def common_block(datasets):
    return "shared" if datasets in (DIVERSITY_DATASETS, *GATED_COHORTS) else "confirmation"


def search_plan(through=10, *, datasets=FINALIST_DATASETS):
    schedule = []
    arms = (common_block(datasets),)
    if datasets not in GATED_COHORTS:
        arms += ("rust", "golem")
    if datasets == CROSS_RESTART_DATASETS:
        arms, through = CROSS_RESTART_ARMS, min(through, 1)
    for trial in range(1, through+1):
        for dataset_index, dataset in enumerate(datasets):
            rotation = (trial-1+dataset_index) % len(arms)
            for arm in arms[rotation:] + arms[:rotation]:
                for restart in range(1, 6):
                    schedule.append(timed.finalist_window(dataset, arm, trial, restart))
    return schedule


def confirmation_keys(through, datasets):
    keys = []
    if datasets == CROSS_RESTART_DATASETS:
        through = min(through, 1)
    for trial in range(1, through+1):
        for index, dataset in enumerate(datasets):
            arms = (None,)
            if datasets == DIVERSITY_DATASETS:
                arms = CONFIRMATION_ARMS[::-1] if (trial-1+index) % 2 else CONFIRMATION_ARMS
            elif datasets == CROSS_RESTART_DATASETS:
                arms = CROSS_RESTART_ARMS[::-1] if index % 2 else CROSS_RESTART_ARMS
            keys.extend((dataset, trial, arm) for arm in arms)
    return keys


def verify_receipt(path):
    payload = path.read_bytes()
    checksum = timed.sha(payload)
    require(path.with_suffix(".sha256").read_text().strip() == checksum, f"Changed receipt {path.name}")
    return json.loads(payload), checksum


def write_receipt(path, record):
    require(not path.exists() and not path.with_suffix(".sha256").exists(), f"Receipt {path.name} already exists")
    write_json(path, record)
    with path.with_suffix(".sha256").open("x") as file:
        file.write(digest(path) + "\n")


class Suite:
    def __init__(self, path, pins):
        self.path = path.resolve()
        self.pins = pins
        self.pin, self.policy_sha = read_policy(self.path)
        self.datasets = tuple(load_pins(pins))
        self.diversity = self.pin["mode"] == DIVERSITY_MODE
        self.quality_gate = self.pin["mode"] in GATED_MODES
        cohorts = {FINALIST_MODE: FINALIST_DATASETS, DIVERSITY_MODE: DIVERSITY_DATASETS,
                   QUALITY_GATE_MODE: QUALITY_GATE_DATASETS, BLOCKED_PROMOTIONS_MODE: BLOCKED_PROMOTIONS_DATASETS,
                   CROSS_RESTART_MODE: CROSS_RESTART_DATASETS}
        require(self.datasets == cohorts.get(self.pin["mode"]) == tuple(self.pin["datasets"]),
                "The active policy or source pins are not the finalist benchmark")
        self.catalogue_path = self.path / "graph-catalogue.json"
        raw = self.catalogue_path.read_bytes()
        require(timed.sha(raw) == self.pin["catalogue_sha256"] == CATALOGUE_SHA256, "Graph catalogue changed")
        self.catalogue = parse_catalogue(raw)
        self.splits, self.folds, self.starters, self.targets, self.runtimes = {}, {}, {}, {}, {}
        import numpy as np

        for dataset in self.datasets:
            work = self.path / dataset
            require(not (work / "sealed").exists(), "Reserved and holdout partitions belong outside the suite")
            dev = work / "development"
            frozen = self.splits[dataset] = FrozenSplit(dev / "split.json")
            split = frozen.manifest
            folds = self.folds[dataset] = fold_manifest(cv_folds(frozen, dev / "folds.json", pins))
            targets = self.targets[dataset] = np.full(split["n_rows"], -1, dtype=int)
            targets[split["splits"]["development"]] = frozen.partition("development")[1]
            starter, runtime = validate_starter(self.path, split, folds, self.catalogue, targets)
            self.starters[dataset], self.runtimes[dataset] = starter, runtime

    @property
    def blocked_promotions(self):
        return self.datasets == BLOCKED_PROMOTIONS_DATASETS

    @property
    def cross_restart(self):
        return self.datasets == CROSS_RESTART_DATASETS

    @property
    def sealed_holdouts(self):
        return self.blocked_promotions or self.cross_restart

    @property
    def last_trial(self):
        return 1 if self.cross_restart else 10

    def confirmation_search_arm(self, arm):
        return arm if self.cross_restart else common_block(self.datasets)

    @contextmanager
    def lock(self):
        with (self.path / "timed.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield

    def audit_path(self, stage, trial):
        return self.path / "checks" / f"{stage}-through-{trial}.json"

    def trial_path(self, stage, dataset, trial, arm=None):
        trial_path = self.path / dataset / stage / f"{trial:02d}"
        return trial_path / arm if arm is not None else trial_path

    def run_path(self, window):
        return timed.window_file(self.path, window)

    def run_files(self, window, run):
        path = self.run_path(window)
        journal = self.path / window["dataset"] / "journals" / path.stem
        return {str(path.relative_to(self.path)): digest(path)} | {
            str((journal / FILES[key]).relative_to(self.path)): sha
            for key, sha in run["timed"]["journals"].items()
        }

    def verify_files(self, files):
        for name, sha in files.items():
            path = self.path / name
            require(path.resolve().is_relative_to(self.path)
                    and ((path.is_file() and digest(path) == sha) if sha is not None else not path.exists()),
                    f"Benchmark artifact changed: {name}")

    def search_inputs(self, dataset, trial, entries, arm=None):
        selected = phase_trials(entries, dataset, trial, self.confirmation_search_arm(arm))
        require(len(selected) == 5, "Missing trials for the confirmation shortlist")
        rows = [fold["score_rows"] for fold in self.folds[dataset]]
        order = confirmation.fold_order(rows)
        starter = self.starters[dataset]["winner"]
        parity = read_json(self.path / dataset / "cv-parity.json")
        raw = parity["starters"][starter["id"]]
        vector = list(confirmation.prediction_vector(raw, order))
        inputs = {"windows": [{"path": str(self.run_path(e["window"])), "sha256": e["run_sha256"]} for e in selected],
                  "starter": starter, "starter_vector": vector, "order": order}
        if arm is not None or self.quality_gate:
            inputs["identity"] = {"dataset": dataset, "trial": trial, "arm": arm or "shared",
                                  "shared_sha256": timed.sha(json_bytes(inputs))}
            inputs["arm"] = (BLOCKED_PROMOTIONS_MODE if self.blocked_promotions else
                             "diversity" if self.cross_restart else arm or "diversity")
        return inputs

    def verify_search_audit(self, through):
        audit, _ = verify_receipt(self.audit_path("search", through))
        require(audit["policy_sha256"] == self.policy_sha
                and audit["host_sha256"] == digest(self.path / "host.json")
                and audit["starters"] == self.starters
                and [e["window"] for e in audit["windows"]] == search_plan(through, datasets=self.datasets)
                and nonoverlapping(audit["windows"]), "Search audit differs from the scheduled suite")
        for entry in audit["windows"]:
            name = str(self.run_path(entry["window"]).relative_to(self.path))
            require(entry["files"].get(name) == entry["run_sha256"], "Audit omitted its search run")
            self.verify_files(entry["files"])
        if through == 1:
            require(all(e["valid"] for e in audit["windows"]), "Both trial 1 search audits must pass")
        return audit

    def verify_shortlists(self):
        receipt, receipt_sha = verify_receipt(self.path / SHORTLIST_RECEIPT)
        search = self.verify_search_audit(self.last_trial)
        require(receipt["policy_sha256"] == self.policy_sha and receipt["starters"] == self.starters
                and receipt["search_audit_sha256"] == digest(self.audit_path("search", self.last_trial)),
                "Shortlist receipt differs from the completed search audit")
        keys = confirmation_keys(self.last_trial, self.datasets)
        require(set(receipt["shortlists"]) == {str_key(*key) for key in keys},
                "Both datasets require all frozen shortlist outcomes")
        shortlists = {}
        for dataset, trial, arm in keys:
            key = str_key(dataset, trial, arm)
            directory = self.trial_path("shortlists", dataset, trial, arm)
            short = confirmation.checked_json(directory / "shortlist.json", receipt["shortlists"][key])
            expected = self.search_inputs(dataset, trial, search["windows"], arm)
            require(read_json(directory / "inputs.json") == expected and short.get("identity") == expected.get("identity"),
                    "Frozen shortlist inputs changed")
            require(short["charged_ns"] + short["remaining_ns"] == self.pin["confirmation_budget_ns"],
                    "Shortlist charge differs from its allocated time")
            self.verify_files({str((directory / name).relative_to(self.path)): sha
                               for name, sha in short["journal"]["files"].items()})
            if self.sealed_holdouts:
                replay = confirmation.shortlist_record(directory, confirmation.shortlist_from_inputs(expected))
                require(short == replay | {"identity": expected["identity"]}, "Frozen shortlist disagrees with replay")
            require(short["timing"]["origin_ns"] >= search["windows"][-1]["finished_ns"],
                    "Shortlist precedes the completed search phase")
            shortlists[key] = short
        require(nonoverlapping([short["timing"] for short in shortlists.values()]), "Shortlist stages overlap")
        return receipt, receipt_sha, search, shortlists


def nonoverlapping(windows):
    return all(a["finished_ns"] <= b["origin_ns"] for a, b in zip(windows, windows[1:]))


def str_key(dataset, trial, arm=None):
    key = f"{dataset}/{trial}"
    return key if arm is None else f"{key}/{arm}"


def search_evidence(suite, window, run):
    timing = run["timed"]
    files = suite.run_files(window, run)
    path = str(suite.run_path(window).relative_to(suite.path))
    require(timing["deadline_ns"] - timing["origin_ns"] == window["time_budget_ns"],
            "Search end differs from its assigned time")
    return {"window": window, "files": files, "run_sha256": files[path],
            "origin_ns": timing["origin_ns"], "finished_ns": timing["finished_ns"], "valid": timing["valid"],
            "counts": run["counts"], "winner": run["winner"]}


def verify_run_runtime(suite, window, run):
    dataset = window["dataset"]
    if run["timed"]["ready"]:
        runtime = run["manifest"]
        expected = cv_workload(suite.splits[dataset].manifest, suite.folds[dataset], suite.catalogue) | {
            "time_budget_ns": window["time_budget_ns"], "window": window,
        }
        require(all(runtime.get(key) == value for key, value in expected.items())
                and timed_environment(runtime, dataset) == suite.runtimes[dataset],
                f"{dataset} search runtime differs from parity")
    if window["trial"] == 1:
        require(run["timed"]["valid"] and (run["timed"]["ready"] or run["stop_reason"] == "deadline"),
                f"{dataset} trial 1 search failed the cutoff gate")
    if suite.cross_restart:
        require(run["timed"]["ready"] and run["timed"]["valid"]
                and run["stop_reason"] != "driver_failure" and run["counts"]["successful"] > 0,
                f"{dataset} cross-restart search failed to produce valid evaluations")


def search(args, suite):
    require(not (suite.path / SHORTLIST_RECEIPT).exists(), "Search phase is already frozen")
    host = timed.pin_host(suite.path)
    require(digest(args.rust_binary) == suite.pin["rust_binary_sha256"], "Rust executable changed")
    if args.trial > 1:
        suite.verify_search_audit(1)
    earlier = search_plan(args.trial-1, datasets=suite.datasets)
    require(all(suite.run_path(window).exists() for window in earlier), "Earlier search trials are missing")
    measured = search_plan(args.trial, datasets=suite.datasets)[len(earlier):]
    completed = [suite.run_path(window).exists() for window in measured]
    require(completed == sorted(completed, reverse=True), "A search window is out of schedule order")
    for window in measured:
        if not suite.run_path(window).exists():
            run = timed.execute_window(args, suite.pin, suite.catalogue, window, host)
            verify_run_runtime(suite, window, run)


def audit_search(args, suite):
    records = []
    schedule = search_plan(args.through_trial, datasets=suite.datasets)
    for dataset in suite.datasets:
        actual = set((suite.path / dataset / "runs").glob("*.json"))
        require(actual == {suite.run_path(window) for window in schedule if window["dataset"] == dataset},
                f"{dataset} terminal files differ from the search schedule")
    for window in schedule:
        run = timed.replay_window(suite.path, suite.pin, suite.catalogue, window)
        dataset = window["dataset"]
        split = suite.splits[dataset].manifest
        folds, targets = suite.folds[dataset], suite.targets[dataset]
        name = str_key(dataset, window["trial"])
        verify_run_runtime(suite, window, run)
        for row in run["evaluations"]:
            validate_evaluation(row, folds, targets, len(row["graph"]["nodes"]), split["n_classes"], name)
        records.append(search_evidence(suite, window, run))
    require(nonoverlapping(records), "Timed search windows overlap or ran out of schedule order")
    if suite.cross_restart:
        for dataset in suite.datasets:
            cached = [entry for entry in records if entry["window"]["dataset"] == dataset
                      and entry["window"]["arm"] == "cached"]
            require(cached[0]["counts"]["cache_hits"] == 0
                    and any(entry["counts"]["cache_hits"] for entry in cached[1:]),
                    f"{dataset} requires a cold first restart and an observed subsequent hit")
    target = suite.audit_path("search", args.through_trial)
    target.parent.mkdir(exist_ok=True)
    write_receipt(target, {"policy_sha256": suite.policy_sha, "windows": records,
                           "host_sha256": digest(suite.path / "host.json"), "starters": suite.starters})
    print(target)


def audit_winner(entries):
    winners = [confirmation.selected_row(e["winner"], e["window"]["restart"]) for e in entries
               if e["valid"] and e["winner"] is not None]
    return min(winners, key=confirmation.rank) if winners else None


def phase_trials(entries, dataset, trial, arm):
    return [e for e in entries if (e["window"]["dataset"], e["window"]["trial"], e["window"]["arm"])
            == (dataset, trial, arm)]


def freeze_shortlists(args, suite):
    require(not (suite.path / SHORTLIST_RECEIPT).exists(), "Shortlists are already frozen")
    audit = suite.verify_search_audit(suite.last_trial)
    paths = {}
    for dataset, trial, arm in confirmation_keys(suite.last_trial, suite.datasets):
        inputs = suite.search_inputs(dataset, trial, audit["windows"], arm)
        directory = suite.trial_path("shortlists", dataset, trial, arm)
        if not (directory / "supervisor.json").exists():
            confirmation.run_stage(directory, "shortlist", inputs, suite.pin["confirmation_budget_ns"])
        require(read_json(directory / "inputs.json") == inputs, "Existing shortlist was built with different inputs")
        expected = confirmation.shortlist_from_inputs(inputs)
        record = confirmation.shortlist_record(directory, expected)
        if "identity" in inputs:
            record["identity"] = inputs["identity"]
        target = directory / "shortlist.json"
        if not target.exists():
            write_json(target, record)
        else:
            require(read_json(target) == record, "Existing shortlist no longer matches the journal")
        paths[str_key(dataset, trial, arm)] = digest(target)
    write_receipt(suite.path / SHORTLIST_RECEIPT, {
        "version": 1, "policy_sha256": suite.policy_sha, "shortlists": paths, "starters": suite.starters,
        "frozen_at_unix_ns": time.time_ns(),
        "search_audit_sha256": digest(suite.audit_path("search", suite.last_trial)),
    })
    print(suite.path / SHORTLIST_RECEIPT)


def confirm(args, suite):
    phase, receipt_sha, search_audit, shortlists = suite.verify_shortlists()
    require(not (suite.path / FINAL_RECEIPT).exists(), "Suite selection is already frozen")
    if args.trial > 1:
        verify_confirmation_audit(suite, 1, receipt_sha)
    earlier = confirmation_keys(args.trial-1, suite.datasets)
    require(all((suite.trial_path("confirmations", *key) / "confirmation.json").exists() for key in earlier),
            "Earlier confirmation trials are missing")
    require(not args.reserve_root.resolve().is_relative_to(suite.path), "Reserve root must be outside the suite")
    if suite.sealed_holdouts:
        for split in suite.splits.values():
            confirmation.verify_reserve_root(args.reserve_root, split.manifest)
    require(timed.pin_host(suite.path) == search_audit["host_sha256"], "Confirmation host has changed")
    measured = confirmation_keys(args.trial, suite.datasets)[len(earlier):]
    completed = [(suite.trial_path("confirmations", *key) / "confirmation.json").exists() for key in measured]
    require(completed == sorted(completed, reverse=True), "A confirmation is out of schedule order")
    for dataset, trial, arm in measured:
        directory = suite.trial_path("confirmations", dataset, trial, arm)
        outcome = directory / "confirmation.json"
        if outcome.exists():
            continue
        key = str_key(dataset, trial, arm)
        short = shortlists[key]
        provisional = audit_winner(phase_trials(search_audit["windows"], dataset, trial,
                                                suite.confirmation_search_arm(arm)))
        split = suite.splits[dataset]
        if short["candidates"] and short["remaining_ns"] > 0:
            inputs = {"candidates": short["candidates"], "runtime": suite.runtimes[dataset],
                      "phase": {"path": str(suite.path / SHORTLIST_RECEIPT), "sha256": receipt_sha},
                      "reserve_root": str(args.reserve_root.resolve()), "split": str(split.path),
                      "split_sha256": split.manifest["frozen_split_sha256"], "catalogue": str(suite.catalogue_path),
                      "catalogue_sha256": CATALOGUE_SHA256, "fedot_root": str(args.fedot_root.resolve()),
                      "golem_root": str(args.golem_root.resolve())}
            if "identity" in short:
                path = suite.trial_path("shortlists", dataset, trial, arm) / "shortlist.json"
                inputs.update(identity=short["identity"], shortlist={"path": str(path), "sha256": phase["shortlists"][key]})
            if not (directory / "supervisor.json").exists():
                confirmation.run_stage(directory, "confirmation", inputs, short["remaining_ns"])
            require(read_json(directory / "inputs.json") == inputs, "Existing confirmation used different inputs")
        else:
            directory.mkdir(parents=True, exist_ok=True)
        result = confirmation.confirmation_record(short, directory, provisional, split.manifest)
        if "identity" in short:
            result["identity"] = short["identity"]
        require(result["reserve_opened_unix_ns"] is None
                or result["reserve_opened_unix_ns"] >= phase["frozen_at_unix_ns"], "Reserved rows opened early")
        write_json(outcome, result)
        label = f"{dataset} {arm or 'confirmation'} trial {trial}"
        print(f"{label}: {result['reason']} {result['counts']}", flush=True)


def audit_confirm(args, suite):
    phase, receipt_sha, search_audit, shortlists = suite.verify_shortlists()
    entries, intervals = [], []
    keys = confirmation_keys(args.through_trial, suite.datasets)
    if suite.quality_gate:
        for dataset in suite.datasets:
            directory = suite.path / dataset / "confirmations"
            require(set(directory.iterdir()) == {suite.trial_path("confirmations", *key)
                                                  for key in keys if key[0] == dataset},
                    "Confirmation inventory differs from the shared schedule")
    for dataset, trial, arm in keys:
        directory = suite.trial_path("confirmations", dataset, trial, arm)
        provisional = audit_winner(phase_trials(search_audit["windows"], dataset, trial,
                                                suite.confirmation_search_arm(arm)))
        key = str_key(dataset, trial, arm)
        short = shortlists[key]
        manifest = suite.splits[dataset].manifest
        replayed = confirmation.confirmation_record(short, directory, provisional, manifest)
        if "identity" in short:
            replayed["identity"] = short["identity"]
        output = directory / "confirmation.json"
        require(replayed == read_json(output), "Confirmation record disagrees with its journal")
        timing, opened = replayed["timing"], replayed["reserve_opened_unix_ns"]
        if timing is not None:
            require(short["charged_ns"] + timing["deadline_ns"] - timing["origin_ns"]
                    == suite.pin["confirmation_budget_ns"] and
                    timing["origin_ns"] >= max(s["timing"]["finished_ns"] for s in shortlists.values()),
                    "Confirmation exceeds its allocated time or precedes a shortlist")
            intervals.append(timing)
            inputs = read_json(directory / "inputs.json")
            require(inputs["phase"]["sha256"] == receipt_sha and inputs["candidates"] == short["candidates"]
                    and inputs["split_sha256"] == manifest["frozen_split_sha256"],
                    "Confirmation executed with different inputs")
            if "identity" in short:
                require(inputs["identity"] == short["identity"] and inputs["shortlist"]["sha256"] == phase["shortlists"][key],
                        "Confirmation belongs to a different shortlist or arm")
            if suite.sealed_holdouts:
                require(inputs["reserve_root"] == manifest["reserve_root"], "Confirmation used a different reserve root")
        elif suite.quality_gate:
            require(set(directory.iterdir()) == {output}, "Unlaunched confirmation has unexpected artifacts")
        require(opened is None or opened >= phase["frozen_at_unix_ns"], "Reserved rows opened before shortlist freeze")
        if args.through_trial == 1:
            require(replayed["valid_timing"], f"{dataset} trial 1 confirmation failed the cutoff gate")
        files = (replayed["journal"] or {}).get("files", {})
        entries.append({
            "dataset": dataset, "trial": trial, "counts": replayed["counts"], "reason": replayed["reason"],
            "valid_timing": replayed["valid_timing"], "winner": replayed["winner"],
            "files": {str(output.relative_to(suite.path)): digest(output)} |
                     {str((directory / name).relative_to(suite.path)): sha for name, sha in files.items()},
        })
        if arm is not None:
            entries[-1]["arm"] = arm
        if "identity" in short:
            entries[-1].update(shared_sha256=short["identity"]["shared_sha256"],
                               metrics=confirmation.confirmation_metrics(short, replayed, len(manifest["splits"]["development"])),
                               shortlist_ns=short["charged_ns"], allocated_ns=short["remaining_ns"] if timing else 0,
                               elapsed_ns=timing["trigger_ns"]-timing["origin_ns"] if timing else 0)
    require(nonoverlapping(intervals), "Confirmation stages overlap or ran out of order")
    target = suite.audit_path("confirmation", args.through_trial)
    write_receipt(target, {"policy_sha256": suite.policy_sha, "shortlist_sha256": receipt_sha, "trials": entries})
    print(target)


def verify_confirmation_audit(suite, through, receipt_sha):
    audit, checksum = verify_receipt(suite.audit_path("confirmation", through))
    require(audit["policy_sha256"] == suite.policy_sha and audit["shortlist_sha256"] == receipt_sha
            and [(e["dataset"], e["trial"], e.get("arm")) for e in audit["trials"]]
            == confirmation_keys(through, suite.datasets),
            "Confirmation audit differs from its pinned suite")
    for entry in audit["trials"]:
        suite.verify_files(entry["files"])
    if through == 1:
        require(all(e["valid_timing"] for e in audit["trials"]), "Both trial 1 confirmation audits must pass")
    return audit, checksum


def union_coverage(rows):
    return {"successful": len(rows), "distinct_graphs": len({row["graph_id"] for row in rows}),
            "distinct_predictions": len({confirmation.prediction_vector(row) for row in rows}),
            "best_f1": max((-row["fitness"] for row in rows), default=None)}


def search_summary(suite, entries):
    runs = [confirmation.checked_json(suite.run_path(e["window"]), e["run_sha256"]) for e in entries]
    restarts, by_restart = [], []
    for entry, run in zip(entries, runs, strict=True):
        window, timing = entry["window"], run["timed"]
        successful = [row for row in run["evaluations"] if "fitness" in row]
        by_restart.append(successful)
        restarts.append({"restart": window["restart"], "seed": window["seed"], "sha256": entry["run_sha256"],
                         "counts": run["counts"] | {"distinct_predictions": union_coverage(successful)["distinct_predictions"]},
                         "elapsed_ns": timing["elapsed_ns"], "allocated_ns": window["time_budget_ns"],
                         "startup_ns": timing["startup_ns"], "cleanup_ns": timing["cleanup_ns"],
                         "stop_reason": run["stop_reason"], "valid_timing": timing["valid"]})
    counts = {key: sum(run["counts"][key] for run in runs) for key in runs[0]["counts"]}
    counts.update({key: value for key, value in union_coverage(sum(by_restart, [])).items() if key != "best_f1"})
    checkpoints = {}
    if entries[-1]["window"]["arm"] in ("rust", "golem"):
        timing = runs[-1]["timed"]
        limit = timing["origin_ns"] + 60 * timed.NANOSECOND
        prefix = [row for row in by_restart[-1] if row["completed_ns"] <= limit]
        path = suite.run_path(entries[-1]["window"])
        journal = path.parent.parent / "journals" / path.stem / "driver.jsonl"
        events, _, _ = timed.read_events(journal)
        attempted = sum(run["counts"]["attempted"] for run in runs[:4])
        attempted += sum(row["kind"] == "admit" and row["at_ns"] < limit for row in events)
        checkpoints["300"] = union_coverage(sum(by_restart[:4], []) + prefix) | {"attempted": attempted}
        require(len(prefix) == timing["checkpoints"]["60"]["completed"], "Fifth window 60-second prefix changed")
    return {"winner": audit_winner(entries), "valid_timing": all(e["valid"] for e in entries),
            "restarts": restarts, "counts": counts, "checkpoints": checkpoints}


def selection_document(suite, when):
    phase, receipt_sha, search_audit, shortlists = suite.verify_shortlists()
    audit, audit_sha = verify_confirmation_audit(suite, suite.last_trial, receipt_sha)
    outcomes = {(e["dataset"], e["trial"], e.get("arm")): e for e in audit["trials"]}
    selected = {}
    common = common_block(suite.datasets)
    for dataset in suite.datasets:
        records, split = {}, suite.splits[dataset]
        if suite.cross_restart:
            for arm in CROSS_RESTART_ARMS:
                history = phase_trials(search_audit["windows"], dataset, 1, arm)
                summary = search_summary(suite, history)
                final = outcomes[dataset, 1, arm]
                key = str_key(dataset, 1, arm)
                short = shortlists[key]
                require(short["identity"]["shared_sha256"] == final["shared_sha256"]
                        and len(history) == 5
                        and sum(item["window"]["time_budget_ns"] for item in history)
                        + suite.pin["confirmation_budget_ns"] == 330_000_000_000,
                        "Cache comparison changed its search identity or time allocation")
                path = suite.trial_path("confirmations", dataset, 1, arm) / "confirmation.json"
                sha = final["files"][str(path.relative_to(suite.path))]
                result = confirmation.checked_json(path, sha)
                starter = next((row for row in result["outcomes"] if row["id"] == 0 and "fitness" in row), None)
                records[f"{arm}-1.json"] = summary | {
                    "winner": final["winner"], "reserve_starter": starter["fitness"] if starter else None,
                    "confirmation_sha256": sha, "shortlist_sha256": phase["shortlists"][key],
                    "confirmation": final["counts"] | {
                        field: final[field] for field in ("shortlist_ns", "allocated_ns", "elapsed_ns")
                    },
                    "valid_timing": summary["valid_timing"] and final["valid_timing"],
                }
            selected[dataset] = {"starter": suite.starters[dataset]["winner"], "runtime": suite.runtimes[dataset],
                                 "inputs": split.manifest, "runs": records}
            continue
        for trial in range(1, 11):
            shared = phase_trials(search_audit["windows"], dataset, trial, common)
            summary = search_summary(suite, shared)
            search_ns = sum(e["window"]["time_budget_ns"] for e in shared)
            require(search_ns + suite.pin["confirmation_budget_ns"] == 330_000_000_000,
                    "Shortlist policy received a different total allocation")
            if suite.quality_gate:
                short = shortlists[str_key(dataset, trial)]
                final = outcomes[dataset, trial, None]
                require(short["identity"]["shared_sha256"] == final["shared_sha256"],
                        "Confirmation audit uses a different shared search block")
                path = suite.trial_path("confirmations", dataset, trial) / "confirmation.json"
                sha = final["files"][str(path.relative_to(suite.path))]
                result = confirmation.checked_json(path, sha)
                gate = confirmation.quality_gate_decisions(short, result, suite.pin["cv_margin"])
                require(gate["reserve-only"]["winner"] == final["winner"], "Reserve-only decision changed")
                stage = final["counts"] | final["metrics"] | {"reason": final["reason"]}
                stage.update({field: final[field] for field in ("shortlist_ns", "allocated_ns", "elapsed_ns")})
                record = summary | {"confirmation": stage, "confirmation_sha256": sha,
                                    "valid_timing": summary["valid_timing"] and final["valid_timing"]}
                if suite.blocked_promotions:
                    shortlist_path = suite.trial_path("shortlists", dataset, trial) / "shortlist.json"
                    stage["scored_ids"] = [row["id"] for row in result["outcomes"] if "fitness" in row]
                    record.update(shortlist_sha256=phase["shortlists"][str_key(dataset, trial)],
                                  shortlist={field: short[field] for field in
                                             ("original_candidates", "candidates", "substitution")})
                    require(record["shortlist_sha256"] == digest(shortlist_path), "Frozen shortlist digest changed")
                records[f"reserve-only-{trial}.json"] = record | {"winner": gate["reserve-only"]["winner"]}
                records[f"cv-gated-{trial}.json"] = record | {"winner": gate["cv-gated"]["winner"], "gate": gate}
                continue
            records[f"provisional-{trial}.json"] = {"winner": summary["winner"], "valid_timing": summary["valid_timing"]}
            for arm in CONFIRMATION_ARMS if suite.diversity else (None,):
                final = outcomes[dataset, trial, arm]
                stage = final["counts"] | {"reason": final["reason"]}
                if arm is not None:
                    identity = shortlists[str_key(dataset, trial, arm)]["identity"]
                    require(identity["shared_sha256"] == final["shared_sha256"],
                            "Confirmation audit uses a different shared search block")
                    stage.update(final["metrics"])
                    stage.update({field: final[field] for field in ("shortlist_ns", "allocated_ns", "elapsed_ns")})
                records[f"{arm or 'confirmation'}-{trial}.json"] = summary | {
                    "winner": final["winner"], "confirmation": stage,
                    "valid_timing": summary["valid_timing"] and final["valid_timing"],
                }
            for arm in ("rust", "golem"):
                history = phase_trials(search_audit["windows"], dataset, trial, arm)
                require(sum(e["window"]["time_budget_ns"] for e in history) == 330_000_000_000,
                        "Search-only policy received a different total allocation")
                records[f"{arm}-{trial}.json"] = search_summary(suite, history)
        selected[dataset] = {"starter": suite.starters[dataset]["winner"], "runtime": suite.runtimes[dataset],
                             "inputs": split.manifest, "runs": records}
    require(when >= phase["frozen_at_unix_ns"], "Final selection precedes the shortlist receipt")
    record = {"version": 1, "policy_sha256": suite.policy_sha, "catalogue_sha256": CATALOGUE_SHA256,
              "shortlist_sha256": receipt_sha, "confirmation_audit_sha256": audit_sha, "datasets": selected,
              "frozen_at_unix_ns": when}
    if suite.diversity:
        record["suite_profile"] = DIVERSITY_MODE
    elif suite.cross_restart:
        record["suite_profile"] = CROSS_RESTART_MODE
    elif suite.quality_gate:
        profile = BLOCKED_PROMOTIONS_MODE if suite.blocked_promotions else QUALITY_GATE_MODE
        record.update(suite_profile=profile, cv_margin=suite.pin["cv_margin"])
    return record


def freeze(args, suite):
    # Reconstruct the whole selection before binding it to the holdout scorer.
    selection = selection_document(suite, time.time_ns())
    selection["frozen_at_unix_ns"] = time.time_ns()
    write_receipt(suite.path / FINAL_RECEIPT, selection)
    print(suite.path / FINAL_RECEIPT)


def score_or_compare(args, suite):
    import finalist_score

    if suite.sealed_holdouts:
        require(args.command == "compare", "This benchmark keeps holdouts sealed")
    frozen, receipt = verify_receipt(suite.path / FINAL_RECEIPT)
    require(frozen == selection_document(suite, frozen["frozen_at_unix_ns"]),
            "Final choice disagrees with the complete audit")
    if args.command == "compare":
        finalist_score.compare(args, frozen, receipt, suite.splits)
        return
    roots = (args.reserve_root.resolve(), args.holdout_root.resolve())
    require(all(not (root.is_relative_to(suite.path) or suite.path.is_relative_to(root)) for root in roots)
            and not (roots[0].is_relative_to(roots[1]) or roots[1].is_relative_to(roots[0])),
            "The reserved, holdout and suite roots must be separate")
    finalist_score.score(args, frozen, receipt, suite.splits, suite.catalogue)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "search", "audit-search", "freeze-shortlists", "confirm", "audit-confirm", "freeze", "score", "compare"):
        command = sub.add_parser(name)
        command.add_argument("--suite", type=Path, required=True)
        command.add_argument("--pins", type=Path, default=FINALIST_PIN_DIR)
        if name in ("prepare", "search"):
            command.add_argument("--rust-binary", type=Path, required=True)
        if name in ("prepare", "confirm", "score"):
            command.add_argument("--reserve-root", type=Path, required=True)
        if name in ("prepare", "score"):
            command.add_argument("--holdout-root", type=Path, required=True)
        if name in ("search", "confirm", "score"):
            for option in ("fedot-root", "golem-root"):
                command.add_argument("--"+option, type=Path, required=True)
        if name in ("search", "confirm"):
            command.add_argument("--trial", type=int, choices=range(1, 11), required=True)
        if name in ("audit-search", "audit-confirm"):
            command.add_argument("--through-trial", type=int, choices=(1, 10), required=True)
        if name == "prepare":
            command.add_argument("--source-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        datasets = tuple(load_pins(args.pins))
        if datasets == CROSS_RESTART_DATASETS:
            from cross_restart_data import prepare_suite
        elif datasets == BLOCKED_PROMOTIONS_DATASETS:
            from blocked_promotions_data import prepare_suite
        elif datasets == QUALITY_GATE_DATASETS:
            from quality_gate_data import prepare_suite
        elif datasets == DIVERSITY_DATASETS:
            from diversity_data import prepare_suite
        else:
            from finalist_data import prepare_suite
        prepare_suite(args.source_dir, args.pins, args.suite, args.rust_binary, args.reserve_root, args.holdout_root)
        return
    args.suite = args.suite.resolve()
    suite = Suite(args.suite, args.pins)
    if suite.cross_restart:
        require(getattr(args, "trial", 1) == 1 and getattr(args, "through_trial", 1) == 1,
                "The cross-restart benchmark has one trial per dataset")
    handlers = {"search": search, "audit-search": audit_search, "freeze-shortlists": freeze_shortlists,
                "confirm": confirm, "audit-confirm": audit_confirm, "freeze": freeze,
                "score": score_or_compare, "compare": score_or_compare}
    with suite.lock():
        handlers[args.command](args, suite)


if __name__ == "__main__":
    main()
