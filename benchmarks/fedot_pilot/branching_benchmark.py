import argparse
import hashlib
import io
import json
import math
import tempfile
import time
from pathlib import Path

from evaluator import Evaluator, FEDOT_REVISION, FIT_SEED, GOLEM_REVISION, THREAD_VARS
from frozen_data import BRANCHING_DATASETS, FrozenSplit, STEEL_SPLITS, digest, freeze_optdigits, freeze_steel, json_bytes
from graph_catalogue import canonical_id, parse_catalogue

DRIVERS = ("rust", "golem")
SEEDS = range(1, 11)
CHECKPOINTS = (6, 12, 24, 36, 48, 60)
TOLERANCE = 1e-8


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_record(path):
    return json.loads(path.read_bytes())


def write_record(path, value):
    with path.open("xb") as file:
        file.write(json_bytes(value) + b"\n")


def load_inputs(development, catalogue_path):
    split = FrozenSplit(development / "split.json")
    manifest = split.manifest
    dataset_hash, known_splits = BRANCHING_DATASETS.get(manifest["dataset"], (None, ()))
    expected_hash = next((sha for seeds, sha in known_splits if seeds == manifest["split_seeds"]), None)
    require(dataset_hash is not None and manifest["dataset_sha256"] == dataset_hash
            and manifest["split_sha256"] == expected_hash
            and hashlib.sha256(json_bytes(manifest["splits"])).hexdigest() == expected_hash,
            "Development data does not use a pinned dataset and split")
    catalogue = catalogue_path.read_bytes()
    return split, parse_catalogue(catalogue), hashlib.sha256(catalogue).hexdigest()


def winner_of(evaluations):
    return min((row for row in evaluations if "fitness" in row),
               key=lambda row: (row["fitness"], row["id"]), default=None)


def validate_run(run, driver, seed, split, catalogue, catalogue_sha256):
    tag = f"{driver} seed {seed}"
    manifest = run["manifest"]
    expected = {
        "fedot_revision": FEDOT_REVISION, "golem_revision": GOLEM_REVISION,
        "dataset": split["dataset"], "dataset_sha256": split["dataset_sha256"],
        "frozen_split_sha256": split["frozen_split_sha256"],
        "n_rows": split["n_rows"], "n_features": split["n_features"], "n_classes": split["n_classes"],
        "splits": split["splits"], "split_seeds": split["split_seeds"], "split_sha256": split["split_sha256"],
        "catalogue_sha256": catalogue_sha256,
        "search_seed": seed, "max_attempts": 60, "max_steps": 9,
        "fit_seed": FIT_SEED, "backend": "cpu", "workers": 1,
        "threads": dict.fromkeys(THREAD_VARS, 1) | {"torch": 1, "torch_interop": 1},
        "operation_groups": [["scaling", "normalization", "poly_features"], ["logit", "knn"]],
        "starting_graphs": [catalogue["graphs"][graph_id] for graph_id in catalogue["starters"]],
        "model_settings": "pinned operation defaults",
    }
    require(run["implementation"] == driver and all(manifest.get(key) == value for key, value in expected.items()),
            f"{tag} has a different benchmark manifest")
    rows = run["evaluations"]
    attempted = len(rows)
    successful = sum("fitness" in row for row in rows)
    steps = run["evolution_steps"]
    reason = run["stop_reason"]
    counts = run["counts"]
    require(6 <= attempted <= 60 and 0 <= steps <= 9 and run["refit"] is None
            and counts["attempted"] == attempted and counts["successful"] == successful
            and counts["failed"] == attempted - successful and counts["reused"] >= 0
            and run["search_started_unix_ns"] > split["frozen_at_unix_ns"]
            and (reason != "evaluation_limit" or attempted == 60)
            and (reason != "generation_limit" or steps == 9),
            f"{tag} has invalid attempt, step or phase accounting")
    require(reason in ("evaluation_limit", "generation_limit", "no_scored_parents",
                       "no_valid_offspring", "evaluator_interrupted", "optimizer_stopped"),
            f"{tag} has no recognized terminal outcome")
    require([row["graph_id"] for row in rows[:6]] == catalogue["starters"]
            and all("fitness" in row for row in rows[:6]), f"{tag} has missing or failed starters")
    for index, row in enumerate(rows):
        require(row["id"] == index and row["graph_id"] in catalogue["graphs"]
                and canonical_id(row["graph"]) == row["graph_id"]
                and ("fitness" in row) != ("error" in row)
                and 0 <= row["generation"] <= steps and math.isfinite(row["elapsed_search_seconds"])
                and "holdout_opened_unix_ns" not in row,
                f"{tag} has an invalid submission {index}")
        if "fitness" in row:
            require(math.isfinite(row["fitness"]) and -1 <= row["fitness"] <= 0
                    and row["fit_rows"] == split["splits"]["train"]
                    and row["score_rows"] == split["splits"]["validation"]
                    and row["fit_started"] and row["fit_completed"]
                    and [item["row_id"] for item in row["predictions"]] == split["splits"]["validation"]
                    and row["node_fits"] == len(row["graph"]["nodes"]),
                    f"{tag} has an invalid development evaluation {index}")
        parents = row.get("parent_ids", [row.get("parent_id")] if row.get("parent_id") is not None else [])
        if index < 6:
            require(not parents and row["edit"] is None and row["generation"] == 0,
                    f"{tag} has invalid starter lineage")
        else:
            require(len(parents) == 1 and 0 <= parents[0] < index and row["generation"] > 0
                    and row["graph_id"] in catalogue["neighbors"][rows[parents[0]]["graph_id"]].get(row["edit"], []),
                    f"{tag} has invalid offspring lineage at {index}")
    best = None
    if not run["interruption"] and reason in ("evaluation_limit", "generation_limit"):
        row = winner_of(rows)
        best = {key: row[key] for key in ("id", "graph_id", "graph", "fitness")}
    require(run["winner"] == best, f"{tag} did not select the earliest best validation result")
    if best is not None:
        require(run["winner_selected_unix_ns"] >= run["search_started_unix_ns"], f"{tag} has invalid selection time")
    return winner_of(rows[:6]), best


def freeze(args):
    split, catalogue, catalogue_hash = load_inputs(args.development, args.catalogue)
    files = {f"{driver}-{seed}.json" for driver in DRIVERS for seed in SEEDS}
    require({path.name for path in args.runs.glob("*.json")} == files,
            "Run directory does not contain exactly the 20 scheduled terminal records")
    records = {}
    starter = starter_fitness = None
    for seed in SEEDS:
        for driver in DRIVERS:
            name = f"{driver}-{seed}.json"
            payload = (args.runs / name).read_bytes()
            run = json.loads(payload)
            best_starter, best = validate_run(run, driver, seed, split.manifest, catalogue, catalogue_hash)
            fitness = [row["fitness"] for row in run["evaluations"][:6]]
            if starter is None:
                starter = {key: best_starter[key] for key in ("id", "graph_id", "fitness")}
                starter_fitness = fitness
            require(starter["graph_id"] == best_starter["graph_id"]
                    and all(abs(left - right) <= TOLERANCE for left, right in zip(starter_fitness, fitness)),
                    f"{name} disagrees with the frozen starter scores or selection")
            records[name] = {
                "sha256": hashlib.sha256(payload).hexdigest(),
                "winner": {key: best[key] for key in ("id", "graph_id", "fitness")} if best else None,
                "stop_reason": run["stop_reason"],
            }
    require(not args.selection.exists() and not args.receipt.exists(), "A selection or receipt already exists")
    write_record(args.selection, {
        "version": 1, "frozen_at_unix_ns": time.time_ns(), "runs": records, "starter": starter,
        "starter_fitness": dict(zip(catalogue["starters"], starter_fitness)),
        "frozen_split_sha256": split.manifest["frozen_split_sha256"],
        "split_sha256": split.manifest["split_sha256"], "catalogue_sha256": catalogue_hash,
    })
    selection_hash = digest(args.selection)
    with args.receipt.open("x") as file:
        file.write(selection_hash + "\n")
    print(selection_hash)


def verified_selection(args):
    payload = args.selection.read_bytes()
    selection_hash = hashlib.sha256(payload).hexdigest()
    require(args.receipt.read_text().strip() == selection_hash, "Selection fingerprint changed")
    selection = json.loads(payload)
    files = {f"{driver}-{seed}.json" for driver in DRIVERS for seed in SEEDS}
    require(selection["version"] == 1 and selection["runs"].keys() == files
            and {path.name for path in args.runs.glob("*.json")} == files, "Frozen run schedule changed")
    runs = {}
    for name, metadata in selection["runs"].items():
        payload = (args.runs / name).read_bytes()
        require(hashlib.sha256(payload).hexdigest() == metadata["sha256"], f"Frozen run {name} changed")
        runs[name] = json.loads(payload)
    return selection, selection_hash, runs


def open_holdout(directory, stem, array_name, split):
    import numpy as np

    payload = (directory / (stem + ".npz")).read_bytes()
    require(hashlib.sha256(payload).hexdigest() == split["partition_sha256"][stem.replace("-", "_")],
            f"Holdout fingerprint changed for {stem}")
    with np.load(io.BytesIO(payload), allow_pickle=False) as arrays:
        require(np.array_equal(arrays["rows"], split["splits"]["test"]), f"Unexpected row order for {stem}")
        return arrays[array_name]


def score(args):
    selection, selection_hash, _ = verified_selection(args)
    split, catalogue, catalogue_hash = load_inputs(args.development, args.catalogue)
    manifest = split.manifest
    require(selection["frozen_split_sha256"] == manifest["frozen_split_sha256"]
            and selection["split_sha256"] == manifest["split_sha256"]
            and selection["catalogue_sha256"] == catalogue_hash, "Frozen data or catalogue changed")
    predictions_path = args.output.with_name("test-predictions.json")
    refit_path = args.output.with_name("test-refits.json")
    require(not any(path.exists() for path in (args.output, predictions_path, refit_path)),
            "Final score, predictions or refit record already exist")
    chosen = {item["winner"]["graph_id"] for item in selection["runs"].values() if item["winner"]}
    chosen.add(selection["starter"]["graph_id"])
    stages, models, predictions = {}, {}, {}
    fit_rows = sorted(manifest["splits"]["train"] + manifest["splits"]["validation"])
    test_rows = manifest["splits"]["test"]
    events = {"frozen_at_unix_ns": selection["frozen_at_unix_ns"], "refit_started_unix_ns": time.time_ns()}
    with tempfile.TemporaryDirectory(prefix="fedot-branching-refit-") as directory:
        evaluator = Evaluator(args.fedot_root, args.golem_root, Path(directory),
                              args.development / "split.json", branching=True)
        from dag_evaluator import DagExecution
        from sklearn.metrics import f1_score
        from threadpoolctl import threadpool_info

        thread_pools = [{"api": pool["internal_api"], "threads": pool["num_threads"]} for pool in threadpool_info()]
        require(all(pool["threads"] == 1 for pool in thread_pools), "A model library is using more than one thread")
        np = evaluator.np
        for graph_id in sorted(chosen):
            entry = stages[graph_id] = {}
            started = time.perf_counter()
            try:
                with evaluator.fit_rng():
                    execution = DagExecution(evaluator.restore(catalogue["graphs"][graph_id]))
                    execution.execute(evaluator.inputs(fit_rows, True), fitting=True)
                entry["node_fits"] = execution.node_fits
                models[graph_id] = execution
            except Exception as exc:
                entry["error"] = {"stage": "refit", "message": f"{type(exc).__name__}: {exc}"}
            entry["refit_seconds"] = time.perf_counter() - started
            entry["refit_finished_unix_ns"] = time.time_ns()
        events["refit_finished_unix_ns"] = time.time_ns()
        write_record(refit_path, {"selection_sha256": selection_hash, "fit_rows": fit_rows, "graphs": stages,
                                  "finished_unix_ns": events["refit_finished_unix_ns"]})
        events["features_opened_unix_ns"] = time.time_ns()
        features = open_holdout(args.holdout, "test-features", "features", manifest)
        require(features.shape == (len(test_rows), manifest["n_features"]) and np.isfinite(features).all(),
                "Unexpected holdout feature array")
        data = evaluator.input_data(test_rows, features.astype(evaluator.features.dtype, copy=False), None)
        for graph_id, execution in models.items():
            started = time.perf_counter()
            try:
                output = execution.execute(data, fitting=False)
                raw = np.asarray(output.predict).reshape(-1)
                require(len(raw) == len(test_rows) and np.isin(raw, np.arange(manifest["n_classes"])).all(),
                        "Unexpected holdout prediction labels")
                predictions[graph_id] = raw.astype(int).tolist()
                stages[graph_id]["node_predictions"] = execution.node_predictions
            except Exception as exc:
                stages[graph_id]["error"] = {"stage": "predict", "message": f"{type(exc).__name__}: {exc}"}
            stages[graph_id]["predict_seconds"] = time.perf_counter() - started
        write_record(predictions_path, {"selection_sha256": selection_hash, "row_ids": test_rows, "graphs": predictions})
        events["predictions_persisted_unix_ns"] = time.time_ns()
        events["labels_opened_unix_ns"] = time.time_ns()
        targets = open_holdout(args.holdout, "test-labels", "targets", manifest)
        require(targets.shape == (len(test_rows),) and np.isin(targets, np.arange(manifest["n_classes"])).all(),
                "Unexpected holdout target labels")
        for graph_id, labels in predictions.items():
            started = time.perf_counter()
            try:
                f1 = -evaluator.measure(data, targets, np.asarray(labels))
                independent = float(f1_score(targets, labels, average="weighted", zero_division=0))
                require(abs(f1 - independent) <= TOLERANCE, "FEDOT and independent F1 disagree")
                stages[graph_id].update(test_f1=f1, independent_test_f1=independent)
            except Exception as exc:
                stages[graph_id]["error"] = {"stage": "score", "message": f"{type(exc).__name__}: {exc}"}
            stages[graph_id]["score_seconds"] = time.perf_counter() - started
    events["scoring_finished_unix_ns"] = time.time_ns()
    write_record(args.output, {"version": 1, "selection_sha256": selection_hash, "events": events,
                               "prediction_sha256": digest(predictions_path), "refit_sha256": digest(refit_path),
                               "fit_rows": fit_rows, "row_ids": test_rows, "targets": targets.tolist(),
                               "thread_pools": thread_pools, "graphs": stages})
    print(args.output)


def paired_intervals(targets, predictions, starter, paired, *, replicates=2000):
    import numpy as np

    labels = np.asarray(targets)
    class_count = int(labels.max()) + 1
    classes = [np.flatnonzero(labels == label) for label in np.unique(labels)]
    rng = np.random.default_rng(104729)
    draws = np.hstack([rng.choice(rows, size=(replicates, len(rows)), replace=True) for rows in classes])
    graph_ids = {graph for run in paired for graph in run.values()} | {starter}
    weighted_scores = {}
    for graph in graph_ids:
        cells = (labels * class_count + np.asarray(predictions[graph]))[draws]
        confusion = np.bincount(
            (cells + np.arange(replicates)[:, None] * class_count**2).ravel(),
            minlength=replicates * class_count**2,
        ).reshape(replicates, class_count, class_count)
        support = confusion.sum(axis=2)
        denominator = support + confusion.sum(axis=1)
        diagonal = confusion.diagonal(axis1=1, axis2=2)
        f1 = np.divide(2 * diagonal, denominator, where=denominator > 0, out=np.zeros_like(diagonal, dtype=float))
        weighted_scores[graph] = (f1 * support).sum(axis=1) / len(labels)
    means = {
        driver: np.stack([weighted_scores[run[driver]] for run in paired]).mean(axis=0) for driver in DRIVERS
    }
    return {driver: np.percentile(values - weighted_scores[starter], [2.5, 97.5]).tolist()
            for driver, values in means.items()}


def gain_kind(gain):
    if gain is None:
        return "unavailable"
    if abs(gain) <= TOLERANCE:
        return "tie"
    return "win" if gain > 0 else "loss"


def fmt(value, *, delta=False):
    if value is None:
        return "—"
    return f"{value:+.6f}" if delta else f"{value:.6f}"


def novel_shape(graph):
    incoming = [0] * len(graph["nodes"])
    for _, child in graph["edges"]:
        incoming[child] += 1
    if max(incoming) == 2:
        return "branching"
    if len(incoming) >= 4:
        return "deeper linear"
    return None


def compare(args):
    from statistics import mean

    selection, selection_hash, runs = verified_selection(args)
    manifest = runs[f"rust-{SEEDS[0]}.json"]["manifest"]
    splits = manifest["splits"]
    scores = read_record(args.test_results)
    prediction_path = args.test_results.with_name("test-predictions.json")
    refit_path = args.test_results.with_name("test-refits.json")
    prediction_record = read_record(prediction_path)
    require(scores["version"] == 1 and scores["selection_sha256"] == prediction_record["selection_sha256"] == selection_hash
            and scores["prediction_sha256"] == digest(prediction_path) and scores["refit_sha256"] == digest(refit_path)
            and scores["row_ids"] == prediction_record["row_ids"] == splits["test"],
            "Final score, predictions or refits do not match the frozen selection")
    events = scores["events"]
    phase_order = ("frozen_at_unix_ns", "refit_started_unix_ns", "refit_finished_unix_ns",
                   "features_opened_unix_ns", "predictions_persisted_unix_ns", "labels_opened_unix_ns",
                   "scoring_finished_unix_ns")
    times = [events[phase] for phase in phase_order]
    require(times == sorted(times) and times[0] == selection["frozen_at_unix_ns"],
            "Holdout access order is invalid")
    starter = selection["starter"]
    starter_id = starter["graph_id"]
    starter_test = scores["graphs"][starter_id].get("test_f1")
    starter_validation = -starter["fitness"]
    split_seeds = manifest["split_seeds"]
    if split_seeds["test"] is None:
        split_description = f"Official test partition. Validation split seed {split_seeds['validation']}."
    else:
        split_description = f"Split seeds {split_seeds['test']} for test and {split_seeds['validation']} for validation."
    lines = [
        "# Pinned branching FEDOT benchmark", "",
        f"{manifest['dataset']}, {len(splits['train']):,} training rows, {len(splits['validation']):,} validation rows "
        f"and {len(splits['test']):,} sealed test rows. "
        "Weighted F1 is reported on a 0–1 scale.", "",
        f"{split_description} Row assignment SHA-256 {selection['split_sha256']}.", "",
        f"Best starter {starter_id} (starter {starter['id'] + 1}). "
        f"Validation F1 **{fmt(starter_validation)}**, test F1 **{fmt(starter_test)}**.", "",
        "## Per-seed gains", "",
        "| Seed | Driver | Winner ID | Graph | Attempts / steps | Stop | Validation F1 | Δ Validation | Test F1 | Δ Test |",
        "| ---: | --- | ---: | --- | ---: | --- | ---: | ---: | ---: | ---: |",
    ]
    paired, wins = [], set()
    tallies = {driver: {phase: dict.fromkeys(("win", "tie", "loss", "unavailable"), 0)
                        for phase in ("validation", "test")} for driver in DRIVERS}
    for seed in SEEDS:
        eligible = {}
        for driver in DRIVERS:
            name = f"{driver}-{seed}.json"
            run = runs[name]
            winner = selection["runs"][name]["winner"]
            graph_id = winner["graph_id"] if winner else None
            val_f1 = -winner["fitness"] if winner else None
            test_f1 = scores["graphs"][graph_id].get("test_f1") if winner else None
            delta_val = val_f1 - starter_validation if val_f1 is not None else None
            delta_test = test_f1 - starter_test if test_f1 is not None and starter_test is not None else None
            validation_kind = gain_kind(delta_val)
            if validation_kind == "win" and graph_id in selection["starter_fitness"]:
                validation_kind = "tie"
            tallies[driver]["validation"][validation_kind] += 1
            tallies[driver]["test"][gain_kind(delta_test)] += 1
            if winner:
                wins.add(graph_id)
            if run["counts"]["attempted"] == 60 and delta_test is not None:
                eligible[driver] = graph_id
            winner_id = winner["id"] if winner else "—"
            graph_label = graph_id[:12] if graph_id else "—"
            lines.append(f"| {seed} | {driver} | {winner_id} | {graph_label} | "
                         f"{run['counts']['attempted']} / {run['evolution_steps']} | {run['stop_reason']} | "
                         f"{fmt(val_f1)} | {fmt(delta_val, delta=True)} | {fmt(test_f1)} | {fmt(delta_test, delta=True)} |")
        if eligible.keys() == set(DRIVERS):
            paired.append(eligible)
    lines.extend(["", "## Paired held-out result", "",
                  f"Eligible 60-attempt pairs **{len(paired)} / {len(SEEDS)}**. "
                  f"Distinct validation-winning graphs **{len(wins)}** across all runs.", "",
                  "| Driver | Validation W / T / L / unavailable | Test W / T / L / unavailable | Paired mean test gain | 95% bootstrap interval |",
                  "| --- | --- | --- | ---: | --- |"])
    intervals = paired_intervals(scores["targets"], prediction_record["graphs"], starter_id, paired) if paired else {}
    for driver in DRIVERS:
        val, test = (" / ".join(map(str, tallies[driver][phase].values())) for phase in ("validation", "test"))
        point = mean(scores["graphs"][item[driver]]["test_f1"] - starter_test for item in paired) if paired else None
        interval = " to ".join(fmt(value, delta=True) for value in intervals.get(driver, [])) or "—"
        lines.append(f"| {driver} | {val} | {test} | {fmt(point, delta=True)} | {interval} |")
    lines.extend(["", "Intervals use 2,000 class-stratified test-row bootstrap replicates, seed 104729. "
                  "Every graph and seed uses the same rows within a replicate. "
                  "The intervals describe held-out row uncertainty conditional on this split and these winners.", "",
                  "## Shared attempt checkpoints", "",
                  "F1 and elapsed time are means across the seed pairs that reached the checkpoint. "
                  "Time ends when all results in the prefix were available.", "",
                  "| Attempts | Seed pairs | Rust best F1 | GOLEM best F1 | Rust elapsed s | GOLEM elapsed s |",
                  "| ---: | ---: | ---: | ---: | ---: | ---: |"])
    for cap in CHECKPOINTS:
        matched = [[runs[f"{driver}-{seed}.json"]["evaluations"][:cap] for driver in DRIVERS] for seed in SEEDS
                   if all(runs[f"{driver}-{seed}.json"]["counts"]["attempted"] >= cap for driver in DRIVERS)]
        quality, seconds = [], []
        for index in range(len(DRIVERS)):
            prefixes = [pair[index] for pair in matched]
            bests = [winner_of(prefix) for prefix in prefixes]
            quality.append(mean(-row["fitness"] for row in bests if row) if any(bests) else None)
            seconds.append(mean(max(row["elapsed_search_seconds"] for row in prefix) for prefix in prefixes)
                           if prefixes else None)
        lines.append(f"| {cap} | {len(matched)} | " + " | ".join(map(fmt, quality + seconds)) + " |")
    lines.extend(["", "## Work and policy", "",
                  "| Driver | Attempts | Successes | Failures | Reused scores | Rejections | Node fits | Distinct evaluated graphs |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
    by_driver = {driver: [runs[f"{driver}-{seed}.json"] for seed in SEEDS] for driver in DRIVERS}
    for driver, group in by_driver.items():
        evaluations = [row for run in group for row in run["evaluations"]]
        counts = [sum(run["counts"][key] for run in group) for key in ("attempted", "successful", "failed", "reused")]
        counts += [sum(len(run["rejected_graphs"]) for run in group),
                   sum(row.get("node_fits", 0) for row in evaluations), len({row["graph_id"] for row in evaluations})]
        lines.append(f"| {driver} | " + " | ".join(map(str, counts)) + " |")
    lines.extend(["", "Mean seconds per run, with each driver executed serially under the common CPU settings.", "",
                  "| Driver | Startup | Search | Evolution | FEDOT fit | FEDOT score | Exchange | Evaluator other | Dispatcher other |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
    fields = ("startup_seconds", "search_seconds", "evolution_seconds", "fit_seconds", "score_seconds",
              "exchange_seconds", "evaluation_other_seconds", "dispatcher_other_seconds")
    for driver, group in by_driver.items():
        lines.append(f"| {driver} | " + " | ".join(fmt(mean(run["timings"][key] for run in group)) for key in fields) + " |")
    lines.append("")
    for driver, group in by_driver.items():
        policy = group[0]["manifest"]
        description = policy["policy"].replace("full-population tournament",
                                               "two-way tournament sampled from the current population")
        details = f". The {policy['reproduction']}" if "reproduction" in policy else ""
        lines.append(f"- **{driver}** {description}{details}.")
    lines.extend(["", "### Novel offspring", ""])
    for driver, group in by_driver.items():
        for kind in ("deeper linear", "branching"):
            evidence = next(((seed, row) for seed, run in zip(SEEDS, group) for row in run["evaluations"]
                             if "fitness" in row and row["graph_id"] not in selection["starter_fitness"]
                             and novel_shape(row["graph"]) == kind), None)
            if evidence:
                seed, row = evidence
                parent = row.get("parent_ids", [row.get("parent_id")])[0]
                lines.append(f"- **{driver} {kind}** seed {seed}, individual {row['id']}, parent {parent}, "
                             f"edit {row['edit']}, graph {row['graph_id']}.")
            else:
                lines.append(f"- **{driver} {kind}** no successful novel graph.")
    lines.extend(["", "## Sealed test scoring", "",
                  "| Graph | Refit s | Prediction s | Metric s | Node fits | Test F1 | Outcome |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | --- |"])
    for graph_id, row in scores["graphs"].items():
        timing = " | ".join(fmt(row.get(key)) for key in ("refit_seconds", "predict_seconds", "score_seconds"))
        stage = row["error"]["stage"] if "error" in row else "scored"
        lines.append(f"| {graph_id[:12]} | {timing} | {row.get('node_fits', '—')} | {fmt(row.get('test_f1'))} | {stage} |")
    lines.extend(["", f"Selection receipt {selection_hash}. The [test record](test-results.json) preserves "
                  "the refit, feature access, prediction and label access timestamps. "
                  "[Raw runs](runs) preserve per-individual timings, lineage, fitness and errors.", ""])
    with args.output.open("x") as file:
        file.write("\n".join(lines))
    print(args.output)


def verify_parity(args):
    from test_dag_evaluator import verify_cases

    with tempfile.TemporaryDirectory(prefix="fedot-branching-parity-") as directory:
        evaluator = Evaluator(args.fedot_root, args.golem_root, Path(directory),
                              args.development / "split.json", branching=True)
        report = json.loads(args.report.read_text())
        if report["manifest"]["frozen_split_sha256"] != evaluator.manifest["frozen_split_sha256"]:
            raise ValueError("Parity report uses different development data")
        verify_cases(evaluator, report["evaluations"])
    print("Live DAG parity passed for every fixture and row-alignment fault.")


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    source = prepare.add_mutually_exclusive_group(required=True)
    source.add_argument("--steel-archive", type=Path)
    source.add_argument("--optdigits-archive", type=Path)
    prepare.add_argument("--output", type=Path, required=True)
    prepare.add_argument("--split-number", type=int, choices=STEEL_SPLITS)
    parity = commands.add_parser("verify-parity")
    parity.add_argument("--fedot-root", type=Path, required=True)
    parity.add_argument("--golem-root", type=Path, required=True)
    parity.add_argument("--development", type=Path, required=True)
    parity.add_argument("--report", type=Path, required=True)
    for name, run in (("freeze", freeze), ("score", score), ("compare", compare)):
        command = commands.add_parser(name)
        for flag in ("runs", "selection", "receipt"):
            command.add_argument(f"--{flag}", type=Path, required=True)
        if name != "compare":
            command.add_argument("--development", type=Path, required=True)
            command.add_argument("--catalogue", type=Path, required=True)
        if name != "freeze":
            command.add_argument("--output", type=Path, required=True)
        if name == "score":
            for flag in ("fedot-root", "golem-root", "holdout"):
                command.add_argument(f"--{flag}", type=Path, required=True)
        if name == "compare":
            command.add_argument("--test-results", type=Path, required=True)
        command.set_defaults(run=run)
    args = parser.parse_args()
    if args.command == "prepare":
        if args.optdigits_archive:
            if args.split_number is not None:
                prepare.error("--split-number applies only to Steel Plates")
            print(freeze_optdigits(args.optdigits_archive, args.output))
        else:
            print(freeze_steel(args.steel_archive, args.output, split_number=args.split_number or 1))
    elif args.command == "verify-parity":
        verify_parity(args)
    else:
        args.run(args)


if __name__ == "__main__":
    main()
