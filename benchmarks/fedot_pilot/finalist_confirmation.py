import argparse
import json
import os
import sys
import time
from decimal import Decimal
from itertools import combinations
from pathlib import Path

from cv_data import (
    BLOCKED_PROMOTIONS_DATASETS, BLOCKED_PROMOTIONS_MODE, CROSS_RESTART_ARMS, CROSS_RESTART_DATASETS,
    CROSS_RESTART_MODE, DIVERSITY_MODE, GATED_MODES, PERMANENT_SEAL_MODES, QUALITY_GATE_POLICY,
)
from timed import Journal, read_events, read_json, require, sha, supervise, write_json

ALLOWANCE_NS = 30_000_000_000
TOLERANCE_NS = 2_000_000_000
CV_MARGIN = QUALITY_GATE_POLICY["cv_margin"]
WORKER = Path(__file__).resolve()


def fold_order(folds):
    rows = [row for fold in folds for row in fold]
    return sorted(range(len(rows)), key=rows.__getitem__)


def prediction_vector(row, order=None):
    labels = bytes(label for fold in row["folds"] for label in fold["labels"])
    return labels if order is None else bytes(labels[i] for i in order)


def selected_row(row, restart):
    return {key: row[key] for key in ("id", "graph_id", "fitness")} | {"restart": restart}


def rank(row):
    return row["fitness"], row["restart"], row["id"]


def disagreement(left, right):
    return sum(a != b for a, b in zip(left, right, strict=True))


def shortlist(runs, starter, starter_vector, order, *, arm=None):
    return shortlist_evidence(runs, starter, starter_vector, order, arm=arm)["candidates"]


def cv_threshold(starter, margin):
    return -Decimal(str(starter["fitness"])) - Decimal(margin)


def shortlist_evidence(runs, starter, starter_vector, order, *, arm=None):
    require(arm in (None, "existing", "diversity", BLOCKED_PROMOTIONS_MODE), "Unknown shortlist arm")
    starter_vector = bytes(starter_vector)
    representatives = {}
    for restart, run in enumerate(runs, 1):
        if not run["timed"]["valid"]:
            continue
        for row in run["evaluations"]:
            if "fitness" not in row:
                continue
            vector = prediction_vector(row, order)
            if vector == starter_vector:
                continue
            choice = selected_row(row, restart)
            if vector not in representatives or rank(choice) < rank(representatives[vector]):
                representatives[vector] = choice | {"prediction_sha256": sha(vector)}
    starter = starter | {"prediction_sha256": sha(starter_vector)}
    ranked = sorted(representatives, key=lambda vector: rank(representatives[vector]))
    if arm is None:
        return {"candidates": [starter, *(representatives[vector] for vector in ranked[:3])]}
    selected = list(range(min(3, len(ranked))))
    if arm in ("diversity", BLOCKED_PROMOTIONS_MODE) and ranked:
        selected = [0]
        remaining = list(range(1, min(10, len(ranked))))
        while remaining and len(selected) < 3:
            compared = [starter_vector, *(ranked[index] for index in selected)]
            best = max(remaining, key=lambda index: min(disagreement(ranked[index], vector) for vector in compared))
            selected.append(best)
            remaining.remove(best)
    def in_cv_order(indices):
        rows = [starter | {"cv_rank": 0, "cv_disagreements": []}]
        earlier = [starter_vector]
        for index in sorted(indices):
            vector = ranked[index]
            rows.append(representatives[vector] | {"cv_rank": index+1,
                                                   "cv_disagreements": [disagreement(vector, other) for other in earlier]})
            earlier.append(vector)
        return rows

    original = in_cv_order(selected)
    if arm != BLOCKED_PROMOTIONS_MODE:
        return {"candidates": original}
    original_graphs = {row["graph_id"] for row in original}
    require(len(original_graphs) == len(original), "A graph appears twice in the original shortlist")
    threshold = cv_threshold(starter, CV_MARGIN)
    below = [index for index, vector in enumerate(ranked)
             if -Decimal(str(representatives[vector]["fitness"])) < threshold]
    decision = {"below_margin_available": bool(below), "threshold": str(threshold),
                "displaced": None, "replacement": None}
    final = original
    if len(original) < 4:
        reason = "short_pool"
    elif any(index in below for index in selected):
        reason = "existing_below_margin"
    else:
        replacement = next((index for index in below if representatives[ranked[index]]["graph_id"]
                            not in original_graphs), None)
        reason = "no_eligible_replacement"
        if replacement is not None:
            final = in_cv_order([index for index in selected if index != max(selected)] + [replacement])
            decision.update(displaced=original[-1]["graph_id"],
                            replacement=representatives[ranked[replacement]]["graph_id"])
            reason = "substituted"
    return {"original_candidates": original, "candidates": final, "substitution": decision | {"reason": reason}}


def confirmation_metrics(short, outcome, cv_rows):
    rows = short["candidates"]
    successful = [bytes(row["labels"]) for row in outcome["outcomes"] if "fitness" in row]
    return {"shortlist_graphs": [row["graph_id"] for row in rows],
            "cv_disagreements": [count/cv_rows for row in rows for count in row["cv_disagreements"]],
            "reserve_disagreements": [disagreement(a, b)/len(a) for a, b in combinations(successful, 2)],
            "distinct_predictions": len(set(successful))}


def quality_gate_decisions(short, outcome, margin=CV_MARGIN):
    from cv_benchmark import known_fitness

    require(margin == CV_MARGIN, "The CV quality gate requires the pinned 0.010 margin")
    candidates = short["candidates"]
    require(all(known_fitness(row.get("fitness")) for row in candidates),
            "Missing or invalid finalist CV score provenance")
    reserve = {}
    for row in outcome["outcomes"]:
        index = row["id"]
        require(type(index) is int and 0 <= index < len(candidates)
                and row["graph_id"] == candidates[index]["graph_id"] and index not in reserve,
                "Confirmation result does not match the shared finalist order")
        require("fitness" not in row or known_fitness(row["fitness"]), "Invalid finalist reserve score")
        reserve[index] = row

    fallback = outcome["counts"]["fallback"]
    starter = reserve.get(0, {})
    require(fallback or (outcome["valid_timing"] and "fitness" in starter),
            "Confirmation replay requires a valid starter reserve score")
    reserve_winner = outcome["winner"]
    gate_winner = reserve_winner if fallback else {key: starter[key] for key in ("id", "graph_id", "fitness")}
    evidence = []
    if candidates:
        starter_cv = -Decimal(str(candidates[0]["fitness"]))
        starter_reserve = -Decimal(str(starter["fitness"])) if "fitness" in starter else None
        threshold = cv_threshold(candidates[0], margin)
        for index, row in enumerate(candidates[1:], 1):
            challenger_cv = -Decimal(str(row["fitness"]))
            result = reserve.get(index, {})
            challenger_reserve = -Decimal(str(result["fitness"])) if "fitness" in result else None
            reserve_delta = (challenger_reserve - starter_reserve
                             if challenger_reserve is not None and starter_reserve is not None else None)
            passes_cv = challenger_cv >= threshold
            improves_reserve = reserve_delta is not None and reserve_delta > 0
            eligible = not fallback and passes_cv and improves_reserve
            evidence.append({"id": index, "graph_id": row["graph_id"],
                             "cv_f1_delta": float(challenger_cv - starter_cv),
                             "reserve_f1_delta": float(reserve_delta) if reserve_delta is not None else None,
                             "passes_cv_margin": passes_cv, "has_reserve_improvement": improves_reserve,
                             "eligible": eligible})
            if eligible and result["fitness"] < gate_winner["fitness"]:
                gate_winner = {key: result[key] for key in ("id", "graph_id", "fitness")}

    changed = gate_winner != reserve_winner
    fallback_reason = "shared_cv_fallback" if reserve_winner is not None else "shared_unavailable"
    return {"reserve-only": {"winner": reserve_winner, "reason": fallback_reason if fallback else "best_reserve"},
            "cv-gated": {"winner": gate_winner,
                         "reason": fallback_reason if fallback else "eligible_challenger" if gate_winner["id"] else "starter"},
            "candidates": evidence, "fallback": fallback, "blocked": changed, "changed": changed}


def checked_json(path, expected):
    payload = Path(path).read_bytes()
    require(sha(payload) == expected, f"Changed benchmark record {path}")
    return json.loads(payload)


def shortlist_from_inputs(inputs):
    runs = [checked_json(item["path"], item["sha256"]) for item in inputs["windows"]]
    require(len(runs) == 5, "Confirmation requires five search windows")
    return shortlist_evidence(runs, inputs["starter"], inputs["starter_vector"], inputs["order"], arm=inputs.get("arm"))


def shortlist_worker(inputs, journal):
    journal.emit("shortlist", **shortlist_from_inputs(inputs))


def verify_reserve_root(root, manifest):
    root = Path(root).absolute()
    bundle = root / manifest["dataset_id"] / "confirmation.npz"
    require(str(root) == manifest.get("reserve_root") and bundle.resolve() == bundle,
            "Reserve path differs from the prepared root or redirects")


def verify_confirmation_shortlist(inputs, phase, manifest):
    mode, identity = manifest.get("suite_profile"), inputs.get("identity")
    if mode not in (CROSS_RESTART_MODE, DIVERSITY_MODE, *GATED_MODES):
        require(identity is None, "Confirmation identity requires a shared shortlist profile")
        return
    require(isinstance(identity, dict) and {"dataset", "trial", "arm"} <= identity.keys() and phase is not None,
            "Confirmation requires a frozen shortlist")
    dataset, trial, arm = (identity[key] for key in ("dataset", "trial", "arm"))
    key = f"{dataset}/{trial}/{arm}"
    if mode in GATED_MODES:
        require(set(identity) == {"dataset", "trial", "arm", "shared_sha256"}
                and type(trial) is int and 1 <= trial <= 10 and arm == "shared"
                and isinstance(identity["shared_sha256"], str) and len(identity["shared_sha256"]) == 64
                and all(char in "0123456789abcdef" for char in identity["shared_sha256"]),
                "Invalid shared confirmation identity")
        key = f"{dataset}/{trial}"
    elif mode == CROSS_RESTART_MODE:
        require(type(trial) is int and trial == 1 and arm in CROSS_RESTART_ARMS,
                "Invalid cross-restart confirmation identity")
    else:
        require(arm in ("existing", "diversity"), "Invalid diversity confirmation identity")
    bound = inputs["shortlist"]
    require(dataset == manifest["dataset_id"] and phase["shortlists"].get(key) == bound["sha256"],
            "Confirmation identity differs from frozen shortlist")
    short = checked_json(bound["path"], bound["sha256"])
    require(short["identity"] == identity and short["candidates"] == inputs["candidates"],
            "Confirmation input differs from frozen shortlist")
    if mode in PERMANENT_SEAL_MODES:
        suite = Path(inputs["phase"]["path"]).parent
        if mode == CROSS_RESTART_MODE:
            expected = {f"{name}/1/{policy}": suite / name / "shortlists" / "01" / policy / "shortlist.json"
                        for name in CROSS_RESTART_DATASETS for policy in CROSS_RESTART_ARMS}
        else:
            expected = {f"{name}/{trial_num}": suite / name / "shortlists" / f"{trial_num:02d}" / "shortlist.json"
                        for name in BLOCKED_PROMOTIONS_DATASETS for trial_num in range(1, 11)}
        require(phase["policy_sha256"] == manifest["policy_sha256"]
                and phase["shortlists"].keys() == expected.keys() and Path(bound["path"]) == expected[key],
                "Confirmation requires the prepared suite's full shortlist receipt")
        for sibling, path in expected.items():
            require(path.resolve() == path, "Frozen shortlist redirects outside its trial")
            checked_json(path, phase["shortlists"][sibling])
        verify_reserve_root(inputs["reserve_root"], manifest)


def confirmation_worker(inputs, journal):
    from evaluator import DeadlineReached, Evaluator
    from finalist_data import open_confirmation

    phase = None
    if inputs.get("phase"):
        receipt = inputs["phase"]
        phase = checked_json(receipt["path"], receipt["sha256"])
    evaluator = Evaluator(inputs["fedot_root"], inputs["golem_root"],
                          os.environ["IRONGOLEM_TIMED_CACHE"], inputs["split"], branching=True)
    from cv_benchmark import timed_environment
    from dag_evaluator import DagExecution
    from threadpoolctl import threadpool_info

    np = evaluator.np
    require(all(pool["num_threads"] == 1 for pool in threadpool_info()),
            "The confirmation evaluator requires single-thread model libraries")
    manifest = evaluator.frozen.manifest
    require(manifest["frozen_split_sha256"] == inputs["split_sha256"],
            "Confirmation split changed before reserve access")
    verify_confirmation_shortlist(inputs, phase, manifest)
    if inputs.get("runtime") is not None:
        require(timed_environment(evaluator.manifest, "finalist confirmation") == inputs["runtime"],
                "Confirmation runtime differs from live parity")
    journal.emit("ready")
    if not journal.before_deadline():
        return
    opened = time.time_ns()
    features, targets = open_confirmation(Path(inputs["reserve_root"]), manifest)
    fit_rows, reserve_rows = (manifest["splits"][name] for name in ("development", "confirmation"))
    journal.emit("reserve", opened_unix_ns=opened, targets=targets.tolist(),
                 score_rows=reserve_rows, fit_rows=fit_rows)
    training = evaluator.inputs(fit_rows, True)
    prediction = evaluator.input_data(reserve_rows, features, None)
    catalogue = checked_json(inputs["catalogue"], inputs["catalogue_sha256"])["graphs"]

    def before_work():
        if not journal.before_deadline():
            raise DeadlineReached()

    for index, candidate in enumerate(inputs["candidates"]):
        if journal.emit("admit", id=index, only_before_deadline=True) is None:
            break
        execution, fit_reported = None, False
        result = {"id": index}
        try:
            with evaluator.fit_rng():
                before_work()
                graph = catalogue[candidate["graph_id"]]
                execution = DagExecution(evaluator.restore(graph), before_fit=before_work)
                execution.execute(training, fitting=True)
                journal.emit("fit_end", id=index, root_fit_invoked=execution.root_fit_invoked,
                             node_fits=execution.node_fits)
                fit_reported = True
                require(execution.root_fit_invoked and execution.node_fits == len(graph["nodes"]),
                        "Unexpected finalist fit work")
                before_work()
                matrix = execution.execute(prediction, fitting=False)
                labels = np.asarray(matrix.predict).reshape(-1)
                require(np.array_equal(matrix.idx, reserve_rows) and len(labels) == len(reserve_rows)
                        and np.isin(labels, np.arange(manifest["n_classes"])).all(),
                        "Unexpected finalist prediction rows or class labels")
                labels = labels.astype(int)
                result.update(fitness=evaluator.measure(prediction, targets, labels), labels=labels.tolist())
        except DeadlineReached:
            break
        except Exception as exc:
            if not fit_reported:
                journal.emit("fit_end", id=index, node_fits=execution.node_fits if execution else 0,
                             root_fit_invoked=execution.root_fit_invoked if execution else False)
            result["error"] = {"stage": "confirmation", "message": f"{type(exc).__name__}: {exc}"}
        completed = journal.emit("outcome", id=index, result=result)
        if completed >= journal.deadline_ns:
            break


def confirmation_result(events, candidates, provisional, start, cutoff, finish, *, manifest=None):
    from cv_benchmark import f1_for, known_fitness, labels_valid, recorded_error

    reserve, ready = None, None
    admissions, fits, payloads, terminal, completed = {}, {}, {}, set(), {}
    late = 0
    previous = start
    for sequence, row in enumerate(events):
        at, kind, index = row["at_ns"], row["kind"], row.get("id")
        require(previous <= at <= finish, "Confirmation journal is outside its process lifetime")
        previous = at
        if kind == "ready":
            require(ready is None and reserve is None, "Repeated confirmation readiness")
            ready = at
        elif kind == "reserve":
            require(reserve is None and not admissions, "Repeated or late reserve opening")
            reserve = row
            if manifest is not None:
                width = manifest["n_classes"]
                expected = manifest["splits"]
                require(row["score_rows"] == expected["confirmation"] and row["fit_rows"] == expected["development"]
                        and labels_valid(row["targets"], len(row["score_rows"]), width),
                        "Confirmation reserve rows or targets differ from the sealed split")
        elif kind == "admit":
            require(reserve is not None and at < cutoff and index == len(admissions) < len(candidates),
                    "Invalid confirmation admission")
            require(index == 0 or index-1 in terminal, "Overlapping confirmation evaluations")
            admissions[index] = at
        elif kind == "fit_end":
            require(index in admissions and index not in fits and type(row["root_fit_invoked"]) is bool
                    and type(row["node_fits"]) is int and row["node_fits"] >= 0, "Invalid finalist fit record")
            if at <= cutoff:
                fits[index] = row
        elif kind == "payload":
            require(index in admissions and index not in terminal, "Unscheduled confirmation payload")
            payloads[sequence] = row
        elif kind == "outcome":
            record = payloads.get(row["payload_seq"])
            require(record is not None and row["payload_seq"] == sequence-1 and record["id"] == index
                    and index not in terminal, "Invalid confirmation payload reference")
            terminal.add(index)
            if at > cutoff:
                late += 1
                continue
            result = record["result"]
            require(result["id"] == index and index in fits and ("fitness" in result) != ("error" in result),
                    "Conflicting on-time confirmation result")
            if "fitness" in result:
                require(known_fitness(result["fitness"]) and fits[index]["root_fit_invoked"],
                        "Invalid finalist fitness or fit accounting")
                if manifest is not None:
                    targets = reserve["targets"]
                    labels = result.get("labels")
                    width = manifest["n_classes"]
                    require(labels_valid(labels, len(targets), width)
                            and abs(f1_for(targets, labels, width) + result["fitness"]) <= 1e-8,
                            "Finalist F1 differs from recorded reserved predictions")
            else:
                require(recorded_error(result["error"]), "Invalid finalist error")
            completed[index] = result | {"completed_ns": at, "graph_id": candidates[index]["graph_id"]}
        else:
            raise ValueError(f"Unexpected confirmation event {kind}")
    successful = [row for row in completed.values() if "fitness" in row]
    confirmed = 0 in completed and "fitness" in completed[0]
    winner = provisional
    if confirmed:
        best = min(successful, key=lambda row: (row["fitness"], row["id"]))
        winner = {key: best[key] for key in ("id", "graph_id", "fitness")}
    return {"winner": winner, "outcomes": list(completed.values()), "ready_ns": ready,
            "reserve_opened_unix_ns": reserve["opened_unix_ns"] if reserve is not None else None,
            "counts": {"shortlisted": len(candidates), "attempted": len(admissions),
                       "successful": len(successful), "failed": len(completed)-len(successful),
                       "incomplete": len(admissions)-len(completed), "late": late,
                       "root_fit_invocations": sum(row["root_fit_invoked"] for row in fits.values()),
                       "unknown_root_fits": len(admissions.keys()-fits.keys()),
                       "node_fits": sum(row["node_fits"] for row in fits.values()), "fallback": not confirmed}}


def read_stage(directory, budget):
    control = read_json(directory / "supervisor.json")
    require(control["deadline_ns"] - control["origin_ns"] == budget
            and control["origin_ns"] <= control["trigger_ns"] <= control["finished_ns"]
            and control["trigger_ns"] <= control["deadline_ns"]
            and control["cleanup_ns"] == control["finished_ns"] - control["trigger_ns"]
            and (control["reason"] != "deadline" or control["trigger_ns"] == control["deadline_ns"]),
            "Finalist stage has inconsistent cutoff evidence")
    rows, _, torn = read_events(directory / "driver.jsonl")
    require(all(control["origin_ns"] <= row["at_ns"] <= control["finished_ns"] for row in rows),
            "Finalist stage event is outside the process lifetime")
    valid = control["group_gone"] and control["cleanup_ns"] <= TOLERANCE_NS
    digests = {name: sha((directory / name).read_bytes()) if (directory / name).is_file() else None
               for name in ("inputs.json", "supervisor.json", "driver.jsonl")}
    return control, rows, valid, {"files": digests, "torn_journal": torn}


def run_stage(directory, mode, inputs, budget, *, command=None):
    directory.mkdir(parents=True)
    path = directory / "inputs.json"
    write_json(path, inputs)
    command = command or [sys.executable, "-B", str(WORKER), mode, str(path)]
    control = supervise(command, directory, budget, TOLERANCE_NS)
    require(control["group_gone"], "Finalist process still owns resources")


def shortlist_record(directory, expected, *, budget=ALLOWANCE_NS):
    control, events, valid, journal = read_stage(directory, budget)
    require(len(events) <= 1 and all(row["kind"] == "shortlist" for row in events), "Invalid shortlist journal")
    elapsed = control["trigger_ns"]-control["origin_ns"]
    completed = valid and events and events[0]["at_ns"] <= control["deadline_ns"]
    require(not completed or {key: events[0].get(key) for key in expected} == expected,
            "Shortlist fails independent replay")
    observed = expected if completed else {"candidates": []}
    if not completed and "substitution" in expected:
        observed.update(original_candidates=None, substitution={
            "below_margin_available": expected["substitution"]["below_margin_available"],
            "threshold": expected["substitution"]["threshold"], "reason": "unavailable",
            "displaced": None, "replacement": None,
        })
    return observed | {"charged_ns": elapsed, "remaining_ns": budget-elapsed,
            "valid_timing": valid, "timing": control, "journal": journal,
            "reason": "ready" if completed else control["reason"]}


def confirmation_record(short, directory, provisional, manifest):
    if not short["candidates"] or short["remaining_ns"] <= 0:
        return confirmation_result([], short["candidates"], provisional, 0, 0, 0) | {
            "valid_timing": short["valid_timing"], "timing": None, "journal": None,
            "reason": "confirmation_allowance_exhausted" if short["remaining_ns"] <= 0 else "shortlist_unavailable"}
    control, events, valid, journal = read_stage(directory, short["remaining_ns"])
    outcome = confirmation_result(events, short["candidates"], provisional, control["origin_ns"],
                                  control["deadline_ns"], control["finished_ns"], manifest=manifest)
    if not valid:
        outcome["winner"] = provisional
        outcome["counts"]["fallback"] = True
    return outcome | {"valid_timing": valid and short["valid_timing"], "timing": control, "journal": journal,
                      "reason": control["reason"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("shortlist", "confirmation"))
    parser.add_argument("inputs", type=Path)
    args = parser.parse_args()
    journal = Journal.from_env("driver")
    require(journal is not None, "A timed finalist stage requires its supervisor")
    try:
        worker = shortlist_worker if args.stage == "shortlist" else confirmation_worker
        worker(read_json(args.inputs), journal)
    finally:
        journal.close()


if __name__ == "__main__":
    main()
