import argparse
import io
import json
import math
import tempfile
import time
from collections import Counter
from pathlib import Path
from statistics import mean

from branching_benchmark import (
    CHECKPOINTS, DRIVERS, SEEDS, TOLERANCE, fmt, gain_kind, open_holdout, read_record, require,
    winner_of, write_record,
)
from cv_data import (
    CATALOGUE_SHA256, CV_PROFILE, DATASETS, FIT_BUDGET, FOLD_COUNT, PIN_DIR, cv_folds, prepare_suite,
    row_hash, sha,
)
from evaluator import Evaluator, FEDOT_REVISION, FIT_SEED, GOLEM_REVISION, THREAD_VARS
from frozen_data import FrozenSplit, digest
from graph_catalogue import canonical_id, parse_catalogue

SCHEDULE = {f"{driver}-{seed}.json": (driver, seed) for seed in SEEDS for driver in DRIVERS}
ENVIRONMENT = ("host", "python", "python_executable", "dependencies", "fedot_source", "golem_source")
LIMITS = ("evaluation_limit", "generation_limit")
REFITS = "test-refits.json"
PREDICTIONS = "test-predictions.json"
SCORES = "test-results.json"


def load_suite(suite, pins):
    payload = (suite / "graph-catalogue.json").read_bytes()
    require(sha(payload) == CATALOGUE_SHA256, "CV requires the pinned graph catalogue")
    splits, folds, inputs = {}, {}, {}
    for dataset in DATASETS:
        development = suite / dataset / "development"
        split = splits[dataset] = FrozenSplit(development / "split.json")
        manifest = split.manifest
        require(manifest["dataset_id"] == dataset and manifest["profile"] == CV_PROFILE,
                f"Unexpected development dataset for {dataset}")
        folds[dataset] = cv_folds(split, development / "folds.json", pins)
        require(digest(development / "development.npz") == manifest["partition_sha256"]["development"],
                f"Development bytes changed for {dataset}")
        inputs[dataset] = {key: manifest[key] for key in (
            "dataset_sha256", "folds_sha256", "frozen_split_sha256", "partition_sha256",
        )}
    return splits, folds, parse_catalogue(payload), inputs


def weighted_f1(confusion):
    import numpy as np

    support = confusion.sum(axis=-1)
    denominator = support + confusion.sum(axis=-2)
    diagonal = confusion.diagonal(axis1=-2, axis2=-1)
    f1 = np.divide(2 * diagonal, denominator, where=denominator > 0, out=np.zeros_like(diagonal, dtype=float))
    return (f1 * support).sum(axis=-1) / support.sum(axis=-1)


def labels_valid(labels, size, classes):
    return isinstance(labels, list) and len(labels) == size and all(
        type(label) is int and 0 <= label < classes for label in labels
    )


def f1_for(targets, labels, classes):
    import numpy as np

    cells = classes * np.asarray(targets) + labels
    return float(weighted_f1(np.bincount(cells, minlength=classes**2).reshape(classes, classes)))


def known_fitness(value):
    return type(value) in (int, float) and math.isfinite(value) and -1 <= value <= 0


def seconds_valid(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def recorded_error(value):
    return isinstance(value, dict) and all(isinstance(value.get(key), str) and value[key] for key in ("stage", "message"))


def fold_manifest(folds):
    return [{"fold": index, "fit_rows_sha256": row_hash(train), "score_rows_sha256": row_hash(score),
             "score_rows": score} for index, (train, score) in enumerate(folds)]


def validate_evaluation(row, expected, targets, n_nodes, classes, tag):
    import numpy as np

    slots = row["folds"]
    require(row["charged_slots"] == FOLD_COUNT and len(slots) == FOLD_COUNT, f"{tag} has missing fit slots")
    pooled = np.empty_like(targets)
    all_scored = True
    for slot, fold in zip(slots, expected, strict=True):
        status, invoked = slot["status"], slot["root_fit_invoked"]
        require(slot["fold"] == fold["fold"], f"{tag} has the wrong fold order")
        if status == "interrupted":
            require(invoked is None and "labels" not in slot and "fitness" not in slot,
                    f"{tag} has an invalid interrupted slot")
            require(row.get("error", {}).get("stage") in ("dispatch", "exchange"),
                    f"{tag} has unknown work without a recorded exchange or dispatch failure")
            all_scored = False
            continue
        score = fold["score_rows"]
        node_fits = slot["node_fits"]
        require(status in ("scored", "failed", "skipped") and type(invoked) is bool
                and all(slot[key] == fold[key] for key in ("fit_rows_sha256", "score_rows_sha256"))
                and type(node_fits) is int and 0 <= node_fits <= n_nodes
                and (not invoked or node_fits == n_nodes)
                and seconds_valid(slot["fit_seconds"]) and seconds_valid(slot["score_seconds"]),
                f"{tag} has inconsistent fold provenance or fit work")
        if status == "scored":
            require(all_scored and invoked and "error" not in slot and known_fitness(slot.get("fitness"))
                    and labels_valid(slot.get("labels"), len(score), classes),
                    f"{tag} has an invalid scored fold")
            require(abs(f1_for(targets[score], slot["labels"], classes) + slot["fitness"]) <= TOLERANCE,
                    f"{tag} fold F1 disagrees with its labels")
            pooled[score] = slot["labels"]
        else:
            require("labels" not in slot and "fitness" not in slot
                    and ((status == "failed" and all_scored and recorded_error(slot.get("error")))
                         or (status == "skipped" and not all_scored and not invoked and node_fits == 0)),
                    f"{tag} has inconsistent failed or skipped fold work")
            all_scored = False
    if "fitness" in row:
        dev = sorted(row_id for fold in expected for row_id in fold["score_rows"])
        require(all_scored and known_fitness(row["fitness"])
                and abs(f1_for(targets[dev], pooled[dev], classes) + row["fitness"]) <= TOLERANCE,
                f"{tag} pooled F1 disagrees with its fold predictions")


def validate_run(run, driver, seed, manifest, expected_folds, catalogue, targets):
    tag = f"{manifest['dataset_id']} {driver} seed {seed}"
    reason = run["stop_reason"]
    startup_failure = reason == "evaluator_startup_failed"
    expected = {key: manifest[key] for key in ("dataset_id", "frozen_split_sha256", "folds_sha256", "profile")}
    expected.update(search_seed=seed, catalogue_sha256=CATALOGUE_SHA256, fit_budget=FIT_BUDGET)
    if not startup_failure:
        expected.update(manifest, fedot_revision=FEDOT_REVISION, golem_revision=GOLEM_REVISION,
                        max_attempts=FIT_BUDGET // FOLD_COUNT, max_steps=9, fit_seed=FIT_SEED,
                        backend="cpu", workers=1, threads=dict.fromkeys(THREAD_VARS, 1) |
                        {"torch": 1, "torch_interop": 1}, cv_folds=expected_folds,
                        operation_groups=[["scaling", "normalization", "poly_features"], ["logit", "knn"]],
                        starting_graphs=[catalogue["graphs"][gid] for gid in catalogue["starters"]],
                        model_settings="pinned operation defaults")
    require(run["implementation"] == driver and all(run["manifest"].get(key) == value for key, value in expected.items()),
            f"{tag} has a different benchmark manifest")
    rows, counts, steps = run["evaluations"], run["counts"], run["evolution_steps"]
    require(reason in (*LIMITS, "no_valid_initial_graph", "no_scored_parents", "no_valid_offspring",
                       "evaluator_interrupted", "optimizer_error", "optimizer_stopped", "evaluator_startup_failed")
            and 0 <= len(rows) <= FIT_BUDGET // FOLD_COUNT and 0 <= steps <= 9 and run["refit"] is None
            and (reason != "evaluation_limit" or len(rows) * FOLD_COUNT == FIT_BUDGET)
            and (reason != "generation_limit" or steps == 9)
            and (reason not in ("evaluator_interrupted", "optimizer_error", "evaluator_startup_failed")
                 or run["interruption"])
            and ((not rows and steps == 0) if startup_failure
                 else manifest["frozen_at_unix_ns"] <= run["search_started_unix_ns"] <= time.time_ns()),
            f"{tag} has invalid terminal accounting")
    starters = catalogue["starters"]
    previous = 0.0
    for index, row in enumerate(rows):
        graph_id = row["graph_id"]
        elapsed = row["elapsed_search_seconds"]
        require(row["id"] == index and graph_id in catalogue["graphs"] and canonical_id(row["graph"]) == graph_id
                and ("fitness" in row) != ("error" in row) and "holdout_opened_unix_ns" not in row
                and ("error" not in row or recorded_error(row["error"]))
                and 0 <= row["generation"] <= steps and seconds_valid(elapsed) and elapsed >= previous,
                f"{tag} has an invalid submission {index}")
        previous = elapsed
        parents = row.get("parent_ids", [row["parent_id"]] if row.get("parent_id") is not None else [])
        if index < len(starters):
            require(graph_id == starters[index] and not parents and row["edit"] is None and row["generation"] == 0,
                    f"{tag} has invalid starter lineage")
        else:
            require(len(parents) == 1 and 0 <= parents[0] < index and row["generation"] > 0
                    and graph_id in catalogue["neighbors"][rows[parents[0]]["graph_id"]].get(row["edit"], []),
                    f"{tag} has invalid offspring lineage at {index}")
        validate_evaluation(row, expected_folds, targets, len(row["graph"]["nodes"]), manifest["n_classes"],
                            f"{tag} submission {index}")
    slots = [slot for row in rows for slot in row["folds"]]
    successful = sum("fitness" in row for row in rows)
    accounted = {
        "attempted": len(rows), "successful": successful, "failed": len(rows) - successful,
        "charged_slots": len(slots), "root_fit_invocations": sum(slot["root_fit_invoked"] is True for slot in slots),
        "unknown_root_fits": sum(slot["root_fit_invoked"] is None for slot in slots),
    }
    require(all(counts.get(key) == value for key, value in accounted.items()) and counts["reused"] >= 0,
            f"{tag} has an irreconcilable fit ledger")
    batches = run.get("batches", [])
    require([index for batch in batches for index in batch["ids"]] == list(range(len(rows)))
            and all(0 < len(batch["ids"]) <= len(starters) and
                    all(rows[index]["elapsed_search_seconds"] == batch["elapsed_search_seconds"] for index in batch["ids"])
                    for batch in batches), f"{tag} has inconsistent dispatch batches")
    best = winner_of(rows) if reason in LIMITS and not run["interruption"] else None
    winner = {key: best[key] for key in ("id", "graph_id", "graph", "fitness")} if best else None
    require(run["winner"] == winner and (run.get("winner_selected_unix_ns") is None if winner is None
            else run["search_started_unix_ns"] <= run["winner_selected_unix_ns"] <= time.time_ns()),
            f"{tag} did not select the earliest best pooled result")
    return best


def scheduled_paths(suite, dataset):
    runs = suite / dataset / "runs"
    require({path.name for path in runs.glob("*.json")} == SCHEDULE.keys(),
            f"{dataset} run directory must contain exactly the 20 scheduled terminal records")
    return {name: runs / name for name in SCHEDULE}


def choice(row):
    return {key: row[key] for key in ("id", "graph_id", "fitness")} if row is not None else None


def freeze(args):
    import numpy as np

    suite = args.suite
    selection_path, receipt_path = suite / "selection.json", suite / "selection.sha256"
    require(not selection_path.exists() and not receipt_path.exists(), "A selection or receipt already exists")
    splits, folds, catalogue, inputs = load_suite(suite, args.pins)
    datasets, environment = {}, None
    for dataset, split in splits.items():
        development = split.manifest["splits"]["development"]
        classes = split.manifest["n_classes"]
        features, labels = split.partition("development")
        require(np.isfinite(features).all() and set(labels) == set(range(classes)),
                f"{dataset} has invalid development features or classes")
        targets = np.full(split.manifest["n_rows"], -1, dtype=int)
        targets[development] = labels
        expected = fold_manifest(folds[dataset])
        records, missing, inconsistent = {}, [], []
        starter = minimum_fitness = maximum_fitness = None
        starter_count = len(catalogue["starters"])
        for name, path in scheduled_paths(suite, dataset).items():
            payload = path.read_bytes()
            run = json.loads(payload)
            best = validate_run(run, *SCHEDULE[name], split.manifest, expected, catalogue, targets)
            if run["stop_reason"] != "evaluator_startup_failed":
                current = {key: run["manifest"][key] for key in ENVIRONMENT}
                environment = current if environment is None else environment
                require(current == environment, f"{dataset} {name} has a different environment")
            initial = run["evaluations"][:starter_count]
            scores = [row.get("fitness") for row in initial]
            records[name] = {"sha256": sha(payload), "winner": choice(best), "stop_reason": run["stop_reason"],
                             "starter_fitness": scores}
            if len(scores) != starter_count or None in scores:
                missing.append(name)
                continue
            current = choice(winner_of(initial))
            if starter is None:
                starter, minimum_fitness, maximum_fitness = current, scores, scores
            else:
                minima = list(map(min, minimum_fitness, scores))
                maxima = list(map(max, maximum_fitness, scores))
                if (current["graph_id"] != starter["graph_id"]
                        or any(high - low > TOLERANCE for low, high in zip(minima, maxima))):
                    inconsistent.append(name)
                else:
                    minimum_fitness, maximum_fitness = minima, maxima
        issues = ([f"missing or failed starters in {', '.join(missing)}"] if missing else [])
        if inconsistent:
            issues.append(f"inconsistent scores or starter choice in {', '.join(inconsistent)}")
        datasets[dataset] = {
            "inputs": inputs[dataset], "runs": records, "starter": starter if not issues else None,
            "starter_unavailable": ", ".join(issues) if issues else None,
        }
    selection = {"version": 1, "frozen_at_unix_ns": time.time_ns(), "catalogue_sha256": CATALOGUE_SHA256,
                 "datasets": datasets}
    write_record(selection_path, selection)
    receipt = digest(selection_path)
    with receipt_path.open("x") as file:
        file.write(receipt + "\n")
    print(receipt)


def verified_suite(suite, pins):
    payload = (suite / "selection.json").read_bytes()
    receipt = sha(payload)
    require((suite / "selection.sha256").read_text().strip() == receipt, "Selection fingerprint changed")
    selection = json.loads(payload)
    splits, _, catalogue, inputs = load_suite(suite, pins)
    require(selection["version"] == 1 and selection["catalogue_sha256"] == CATALOGUE_SHA256
            and selection["datasets"].keys() == inputs.keys(), "Frozen suite changed")
    runs = {}
    for dataset, path_inputs in inputs.items():
        frozen = selection["datasets"][dataset]
        require(frozen["inputs"] == path_inputs and frozen["runs"].keys() == SCHEDULE.keys(),
                f"{dataset} frozen inputs or run schedule changed")
        runs[dataset] = {}
        for name, path in scheduled_paths(suite, dataset).items():
            payload = path.read_bytes()
            require(sha(payload) == frozen["runs"][name]["sha256"], f"Frozen run {dataset}/{name} changed")
            runs[dataset][name] = json.loads(payload)
    return selection, receipt, splits, catalogue, runs


def chosen_graphs(frozen):
    choices = [frozen["starter"], *(run["winner"] for run in frozen["runs"].values())]
    return sorted({row["graph_id"] for row in choices if row is not None})


def open_labels(directory, dataset, manifest):
    import numpy as np

    payload = (directory / "test-labels.npz").read_bytes()
    require(sha(payload) == manifest["partition_sha256"]["test_labels"], f"{dataset} holdout label fingerprint changed")
    with np.load(io.BytesIO(payload), allow_pickle=False) as arrays:
        require(np.array_equal(arrays["rows"], manifest["splits"]["test"]), f"{dataset} holdout label rows changed")
        return arrays["targets"], arrays["groups"] if dataset == "har" else None


def validate_targets(targets, groups, dataset, manifest):
    row_count = len(manifest["splits"]["test"])
    classes = manifest["n_classes"]
    require(labels_valid(targets, row_count, classes) and set(targets) == set(range(classes)),
            f"Invalid {dataset} test targets")
    require((isinstance(groups, list) and len(groups) == row_count
             and all(type(group) is int and group > 0 for group in groups)) if dataset == "har" else groups is None,
            f"Invalid {dataset} test groups")


def score(args):
    suite = args.suite
    selection, receipt, splits, catalogue, _ = verified_suite(suite, args.pins)
    require(not any((suite / name).exists() for name in (REFITS, PREDICTIONS, SCORES)),
            "Final refits, predictions or scores already exist")
    events = {"frozen_at_unix_ns": selection["frozen_at_unix_ns"], "refit_started_unix_ns": time.time_ns()}
    refits, predicted, scored = {}, {}, {}
    with tempfile.TemporaryDirectory(prefix="fedot-cv-refit-") as directory:
        evaluators, models, test_data = {}, {}, {}
        for dataset, split in splits.items():
            cache = Path(directory) / dataset
            cache.mkdir()
            evaluator = evaluators[dataset] = Evaluator(args.fedot_root, args.golem_root, cache, split.path,
                                                        branching=True)
            require(evaluator.frozen.manifest == split.manifest, f"{dataset} split changed during scorer startup")
            from dag_evaluator import DagExecution
            from threadpoolctl import threadpool_info

            pools = [{"api": pool["internal_api"], "threads": pool["num_threads"]} for pool in threadpool_info()]
            require(all(pool["threads"] == 1 for pool in pools), "A model library is using more than one thread")
            fit_rows = split.manifest["splits"]["development"]
            executions = models[dataset] = {}
            graphs = {}
            refits[dataset] = {"fit_rows": fit_rows, "graphs": graphs, "thread_pools": pools}
            for graph_id in chosen_graphs(selection["datasets"][dataset]):
                graph = catalogue["graphs"][graph_id]
                started, execution = time.perf_counter(), None
                entry = graphs[graph_id] = {}
                try:
                    with evaluator.fit_rng():
                        execution = DagExecution(evaluator.restore(graph))
                        execution.execute(evaluator.inputs(fit_rows, True), fitting=True)
                    require(execution.root_fit_invoked and execution.node_fits == len(graph["nodes"]),
                            "Unexpected refit work")
                    executions[graph_id] = execution
                except Exception as exc:
                    entry["error"] = {"stage": "refit", "message": f"{type(exc).__name__}: {exc}"}
                entry.update(root_fit_invoked=execution is not None and execution.root_fit_invoked,
                             node_fits=execution.node_fits if execution is not None else 0,
                             refit_seconds=time.perf_counter() - started, finished_unix_ns=time.time_ns())
        write_record(suite / REFITS, {"selection_sha256": receipt, "datasets": refits})
        events["refits_persisted_unix_ns"] = time.time_ns()

        for dataset, split in splits.items():
            evaluator = evaluators[dataset]
            np = evaluator.np
            manifest = split.manifest
            rows = manifest["splits"]["test"]
            graphs = {}
            predicted[dataset] = {"row_ids": rows, "graphs": graphs, "features_opened_unix_ns": time.time_ns()}
            features = open_holdout(args.seal_root / dataset, "test-features", "features", manifest)
            require(features.shape == (len(rows), manifest["n_features"]) and np.isfinite(features).all(),
                    f"Unexpected {dataset} holdout feature array")
            data = test_data[dataset] = evaluator.input_data(rows, features.astype(evaluator.features.dtype, copy=False),
                                                            None)
            for graph_id, fit in refits[dataset]["graphs"].items():
                entry = graphs[graph_id] = {}
                if "error" in fit:
                    entry["error"] = fit["error"]
                    continue
                started = time.perf_counter()
                try:
                    execution = models[dataset][graph_id]
                    output = execution.execute(data, fitting=False)
                    raw = np.asarray(output.predict).reshape(-1)
                    require(np.array_equal(output.idx, rows) and len(raw) == len(rows)
                            and np.isin(raw, np.arange(manifest["n_classes"])).all(),
                            "Unexpected holdout prediction rows or labels")
                    entry.update(labels=raw.astype(int).tolist(), node_predictions=execution.node_predictions)
                except Exception as exc:
                    entry["error"] = {"stage": "predict", "message": f"{type(exc).__name__}: {exc}"}
                entry.update(predict_seconds=time.perf_counter() - started, finished_unix_ns=time.time_ns())
        write_record(suite / PREDICTIONS, {"selection_sha256": receipt, "datasets": predicted})
        events["predictions_persisted_unix_ns"] = time.time_ns()

        for dataset, split in splits.items():
            evaluator = evaluators[dataset]
            manifest = split.manifest
            opened = time.time_ns()
            targets, groups = open_labels(args.seal_root / dataset, dataset, manifest)
            labels, units = targets.tolist(), groups.tolist() if groups is not None else None
            validate_targets(labels, units, dataset, manifest)
            graphs = {}
            scored[dataset] = {"row_ids": manifest["splits"]["test"], "targets": labels, "groups": units,
                               "labels_opened_unix_ns": opened, "graphs": graphs}
            for graph_id, prediction in predicted[dataset]["graphs"].items():
                entry = graphs[graph_id] = {}
                if "error" in prediction:
                    entry["error"] = prediction["error"]
                    continue
                started = time.perf_counter()
                try:
                    predicted_labels = prediction["labels"]
                    f1 = -evaluator.measure(test_data[dataset], targets, evaluator.np.asarray(predicted_labels))
                    independent = f1_for(labels, predicted_labels, manifest["n_classes"])
                    require(abs(f1 - independent) <= TOLERANCE, "FEDOT and independent F1 disagree")
                    entry.update(test_f1=f1, independent_test_f1=independent)
                except Exception as exc:
                    entry["error"] = {"stage": "score", "message": f"{type(exc).__name__}: {exc}"}
                entry["score_seconds"] = time.perf_counter() - started
    events["scoring_finished_unix_ns"] = time.time_ns()
    write_record(suite / SCORES, {"version": 1, "selection_sha256": receipt, "events": events, "datasets": scored,
                                 "refit_sha256": digest(suite / REFITS), "prediction_sha256": digest(suite / PREDICTIONS)})
    print(suite / SCORES)


def verified_scores(suite, selection, receipt, splits):
    scores = read_record(suite / SCORES)
    prediction_bytes, refit_bytes = ((suite / name).read_bytes() for name in (PREDICTIONS, REFITS))
    require(scores["refit_sha256"] == sha(refit_bytes) and scores["prediction_sha256"] == sha(prediction_bytes),
            "Final refits or predictions changed")
    predictions, refits = json.loads(prediction_bytes), json.loads(refit_bytes)
    require(scores["version"] == 1
            and all(record["selection_sha256"] == receipt and record["datasets"].keys() == splits.keys()
                    for record in (scores, predictions, refits)),
            "Final refits, predictions or scores do not match the frozen selection")
    events = scores["events"]
    frozen, refit_start, refit_end, prediction_end, scoring_end = [events[key] for key in (
        "frozen_at_unix_ns", "refit_started_unix_ns", "refits_persisted_unix_ns",
        "predictions_persisted_unix_ns", "scoring_finished_unix_ns",
    )]
    require(frozen == selection["frozen_at_unix_ns"] and frozen <= refit_start <= refit_end <= prediction_end <= scoring_end,
            "Suite holdout access order is invalid")
    for dataset, split in splits.items():
        fit, predicted, scored = (record["datasets"][dataset] for record in (refits, predictions, scores))
        manifest = split.manifest
        rows, classes = manifest["splits"]["test"], manifest["n_classes"]
        graph_ids = set(chosen_graphs(selection["datasets"][dataset]))
        feature_open = predicted["features_opened_unix_ns"]
        require(fit["fit_rows"] == manifest["splits"]["development"] and predicted["row_ids"] == scored["row_ids"] == rows
                and all(record["graphs"].keys() == graph_ids for record in (fit, predicted, scored))
                and refit_end <= feature_open <= prediction_end <= scored["labels_opened_unix_ns"] <= scoring_end,
                f"{dataset} has inconsistent holdout rows, graphs or phase order")
        validate_targets(scored["targets"], scored["groups"], dataset, manifest)
        for graph_id in graph_ids:
            refit, prediction, score = (record["graphs"][graph_id] for record in (fit, predicted, scored))
            require(refit_start <= refit["finished_unix_ns"] <= refit_end,
                    f"{dataset} refit {graph_id} is outside the refit phase")
            if "error" in refit:
                require(prediction.get("error") == refit["error"] and "labels" not in prediction,
                        f"{dataset} predicted after failed refit {graph_id}")
            else:
                require(refit["root_fit_invoked"] is True
                        and feature_open <= prediction["finished_unix_ns"] <= prediction_end,
                        f"{dataset} prediction {graph_id} is outside the prediction phase")
            if "error" in prediction:
                require(score.get("error") == prediction["error"] and "test_f1" not in score,
                        f"{dataset} scored after failed prediction {graph_id}")
                continue
            labels = prediction["labels"]
            require(labels_valid(labels, len(rows), classes), f"{dataset} has invalid predictions for {graph_id}")
            if "error" in score:
                require("test_f1" not in score, f"{dataset} failed score has fitness for {graph_id}")
            else:
                independent = f1_for(scored["targets"], labels, classes)
                require(all(abs(score[key] - independent) <= TOLERANCE for key in ("test_f1", "independent_test_f1")),
                        f"{dataset} test F1 disagrees with saved labels for {graph_id}")
    return scores["datasets"], predictions["datasets"]


def paired_bounds(targets, predictions, starter, paired, *, groups=None, replicates=10000):
    import numpy as np

    labels = np.asarray(targets)
    classes = int(labels.max()) + 1
    graph_ids = sorted({graph_id for pair in paired for graph_id in pair.values()} | {starter})
    axes = {graph_id: index for index, graph_id in enumerate(graph_ids)}
    if groups is None:
        unit_ids = np.arange(len(labels))
        strata = [np.flatnonzero(labels == label) for label in np.unique(labels)]
        unit_count = len(labels)
    else:
        units, unit_ids = np.unique(groups, return_inverse=True)
        unit_count = len(units)
        strata = [np.arange(unit_count)]
    counts = np.zeros((unit_count, len(graph_ids), classes, classes))
    np.add.at(counts, (unit_ids[None, :], np.arange(len(graph_ids))[:, None], labels[None, :],
                       np.asarray([predictions[graph_id] for graph_id in graph_ids])), 1)

    rng = np.random.default_rng(104729)
    seed_indices = np.empty((replicates, len(paired)), dtype=int)
    weights = np.empty((replicates, unit_count))
    for replicate in range(replicates):
        seed_indices[replicate] = rng.choice(len(paired), size=len(paired), replace=True)
        units = np.concatenate([rng.choice(rows, size=len(rows), replace=True) for rows in strata])
        weights[replicate] = np.bincount(units, minlength=unit_count)

    confusion = (weights @ counts.reshape(unit_count, -1)).reshape(replicates, len(graph_ids), classes, classes)
    scores = weighted_f1(confusion)
    bounds = {}
    for driver in DRIVERS:
        sampled_graphs = np.asarray([axes[pair[driver]] for pair in paired])[seed_indices]
        changes = np.take_along_axis(scores, sampled_graphs, axis=1) - scores[:, axes[starter], None]
        bounds[driver] = float(np.quantile(changes.mean(axis=1), 0.0125, method="linear"))
    return bounds


def checkpoint(run, charged):
    rows = run["evaluations"][:charged // FOLD_COUNT]
    if len(rows) * FOLD_COUNT != charged:
        return None, None, None, None
    slots = [slot for row in rows for slot in row["folds"]]
    confirmed = sum(slot["root_fit_invoked"] is True for slot in slots)
    unknown = sum(slot["root_fit_invoked"] is None for slot in slots)
    if unknown:
        return confirmed, unknown, None, None
    best = winner_of(rows)
    last_id = rows[-1]["id"]
    batch_end = next(batch["ids"][-1] for batch in run["batches"] if last_id in batch["ids"])
    return confirmed, 0, -best["fitness"] if best is not None else None, (
        rows[-1]["elapsed_search_seconds"] if batch_end == last_id else None
    )


def reliable(bounds):
    return {driver: all(bounds[dataset].get(driver) is not None and bounds[dataset][driver] > 0
                        for dataset in DATASETS) for driver in DRIVERS}


def compare(args):
    suite = args.suite
    selection, receipt, splits, _, runs = verified_suite(suite, args.pins)
    scores, predictions = verified_scores(suite, selection, receipt, splits)
    lines = ["# FEDOT cross-validation winner selection", "",
             "Weighted F1 on a 0–1 scale. Gains are measured against the shared best starter.",
             f"Selection SHA-256 `{receipt}`.", ""]
    bounds = {}
    for dataset, split in splits.items():
        frozen, heldout = selection["datasets"][dataset], scores[dataset]
        starter = frozen["starter"]
        starter_id = starter["graph_id"] if starter else None
        starter_oof = -starter["fitness"] if starter else None
        starter_test = heldout["graphs"].get(starter_id, {}).get("test_f1")
        parts = split.manifest["splits"]
        units = (f"{len(set(heldout['groups']))} test subjects" if heldout["groups"] is not None
                 else "student records as test units")
        lines.extend([f"## {split.manifest['dataset']}", "",
                      f"{len(parts['development']):,} development rows, {len(parts['test']):,} test rows, {units}.", ""])
        if starter is None:
            lines.append(f"Shared best starter unavailable. {frozen['starter_unavailable']}.")
        else:
            lines.append(f"Best starter `{starter_id}` (starter {starter['id'] + 1}). "
                         f"OOF F1 **{fmt(starter_oof)}**, test F1 **{fmt(starter_test)}**.")
        lines.extend(["", "| Seed | Driver | Winner ID / graph | Slots / root fits / unknown | "
                      "Failed / reused / rejected | Steps | Stop | OOF F1 | Δ OOF | Test F1 | Δ Test | Paired endpoint |",
                      "| ---: | --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | --- |"])
        paired, gains = [], {driver: {"oof": [], "test": [], "eligible": []} for driver in DRIVERS}
        for seed in SEEDS:
            pair, ineligible, seed_lines = {}, [], []
            if starter_test is None:
                ineligible.append("starter test F1 unavailable")
            for driver in DRIVERS:
                name = f"{driver}-{seed}.json"
                run = runs[dataset][name]
                counts = run["counts"]
                winner = frozen["runs"][name]["winner"]
                graph_id = pair[driver] = winner["graph_id"] if winner else None
                winner_text = f"{winner['id']} / `{graph_id}`" if winner else "—"
                oof = -winner["fitness"] if winner else None
                test = heldout["graphs"].get(graph_id, {}).get("test_f1")
                gain_oof = oof - starter_oof if oof is not None and starter_oof is not None else None
                gain_test = test - starter_test if test is not None and starter_test is not None else None
                gains[driver]["oof"].append(gain_oof)
                gains[driver]["test"].append(gain_test)
                work = [counts[key] for key in ("charged_slots", "root_fit_invocations", "unknown_root_fits")]
                if work != [FIT_BUDGET, FIT_BUDGET, 0]:
                    ineligible.append(f"{driver} incomplete fit work")
                if test is None:
                    ineligible.append(f"{driver} winner test F1 unavailable")
                seed_lines.append(f"| {seed} | {driver} | {winner_text} | {' / '.join(map(str, work))} | "
                                  f"{counts['failed']} / {counts['reused']} / {len(run.get('rejected_graphs', []))} | "
                                  f"{run['evolution_steps']} | {run['stop_reason']} | {fmt(oof)} | "
                                  f"{fmt(gain_oof, delta=True)} | {fmt(test)} | {fmt(gain_test, delta=True)} |")
            endpoint = ", ".join(ineligible) if ineligible else "eligible"
            lines.extend(f"{line} {endpoint} |" for line in seed_lines)
            if not ineligible:
                paired.append(pair)
                for driver in DRIVERS:
                    gains[driver]["eligible"].append(gains[driver]["test"][-1])

        errors = [(graph_id, entry["error"]) for graph_id, entry in heldout["graphs"].items() if "error" in entry]
        if errors:
            lines.extend(["", "Held-out failures", ""])
            lines.extend(f"- `{graph_id}` ({error['stage']}) — {error['message'].replace(chr(10), ' ')}"
                         for graph_id, error in errors)

        complete = len(paired) == len(SEEDS)
        bounds[dataset] = paired_bounds(
            heldout["targets"], {gid: row["labels"] for gid, row in predictions[dataset]["graphs"].items()
                                 if "labels" in row},
            starter_id, paired, groups=heldout["groups"],
        ) if complete else {}
        lines.extend(["", f"Eligible pairs **{len(paired)}/{len(SEEDS)}**.", ""])
        for driver in DRIVERS:
            for phase in ("oof", "test"):
                tally = Counter(map(gain_kind, gains[driver][phase]))
                lines.append(f"- {driver} {phase.upper()} gains — {tally['win']} wins, {tally['tie']} ties, "
                             f"{tally['loss']} losses, {tally['unavailable']} unavailable.")
            observed = gains[driver]["eligible"]
            observed_text = fmt(mean(observed), delta=True) if observed else "—"
            bound = bounds[dataset].get(driver)
            bound_text = f"{bound:+.10f}" if bound is not None else "unavailable (incomplete paired cohort)"
            lines.append(f"- {driver} mean test gain over eligible pairs **{observed_text}**. "
                         f"Adjusted lower bound **{bound_text}**.")

        lines.extend(["", "### Charged-slot checkpoints", "",
                      "Elapsed search time is shown when a completed dispatch ends at the checkpoint. "
                      "Timing ratios require equal confirmed root fits.",
                      "", "| Seed | Slots | Rust fits / unknown | GOLEM fits / unknown | Rust best OOF | GOLEM best OOF | "
                      "Rust seconds | GOLEM seconds | GOLEM / Rust time |",
                      "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
        for seed in SEEDS:
            for checkpoint_size in CHECKPOINTS:
                charged = checkpoint_size * FOLD_COUNT
                rust, golem = (checkpoint(runs[dataset][f"{driver}-{seed}.json"], charged) for driver in DRIVERS)
                left, right = rust[3], golem[3]
                ratio = right / left if left and right is not None and rust[:2] == golem[:2] else None
                work = [f"{side[0]} / {side[1]}" if side[0] is not None else "—" for side in (rust, golem)]
                lines.append(f"| {seed} | {charged} | {work[0]} | {work[1]} | {fmt(rust[2])} | {fmt(golem[2])} | "
                             f"{fmt(left)} | {fmt(right)} | {fmt(ratio)} |")
        lines.append("")
    lines.extend(["## Reliability decision", "",
                  "The one-sided lower bound is the linear 1.25th percentile of 10,000 paired bootstrap replicates, "
                  "using a Bonferroni adjustment for four comparisons at a nominal 5% family error rate. "
                  "Both drivers share seed and test-unit draws within each dataset. HAR draws whole subjects and "
                  "student outcomes draw rows within classes. Each dataset resets the generator to seed 104729.", "",
                  "Reliability requires all ten pairs and a strictly positive adjusted lower bound on each dataset. "
                  "The conclusion applies to these two datasets and their fixed test splits.", ""])
    for driver, decision in reliable(bounds).items():
        reasons = []
        for dataset in DATASETS:
            bound = bounds[dataset].get(driver)
            if bound is None:
                reasons.append(f"{dataset} has incomplete pairs")
            elif bound <= 0:
                reasons.append(f"{dataset} lower bound is at or below zero")
        conclusion = "**reliable**" if decision else "**unestablished** (" + ", ".join(reasons) + ")"
        lines.append(f"- {driver} {conclusion}.")
    output = suite / "comparison.md"
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(output)


def main():
    parser = argparse.ArgumentParser(description="Run the preregistered FEDOT CV comparison")
    subcommands = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "freeze", "score", "compare"):
        command = subcommands.add_parser(name)
        command.add_argument("--suite", type=Path, required=True)
        command.add_argument("--pins", type=Path, default=PIN_DIR)
        if name == "prepare":
            command.add_argument("--source-dir", type=Path, required=True)
        elif name == "score":
            command.add_argument("--seal-root", type=Path, required=True)
            command.add_argument("--fedot-root", type=Path, required=True)
            command.add_argument("--golem-root", type=Path, required=True)
    parity = subcommands.add_parser("verify-parity")
    for flag in ("development", "fedot-root", "golem-root", "report"):
        parity.add_argument(f"--{flag}", type=Path, required=True)

    args = parser.parse_args()
    if args.command == "prepare":
        prepare_suite(args.source_dir, args.pins, args.suite)
    elif args.command == "verify-parity":
        from test_cv_evaluator import verify_live

        verify_live(args)
    else:
        {"freeze": freeze, "score": score, "compare": compare}[args.command](args)


if __name__ == "__main__":
    main()
