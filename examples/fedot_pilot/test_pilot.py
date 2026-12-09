import argparse
import json
import math
import random
import tempfile
from pathlib import Path

from frozen_data import FrozenSplit

TOLERANCE = 1e-8


def load_report(path):
    return json.loads(path.read_text())


def graph_key(graph):
    (parent, child), = graph["edges"]
    return json.dumps([graph["nodes"][parent], graph["nodes"][child]], sort_keys=True)


def validate_counts(report):
    counts, records = report["counts"], report["evaluations"]
    assert counts["attempted"] == len(records) <= 12, counts
    assert counts["attempted"] == counts["successful"] + counts["failed"], counts
    assert counts["failed"] == sum("error" in row for row in records)
    assert counts["successful"] == sum("fitness" in row for row in records)
    assert [row["id"] for row in records] == list(range(len(records)))
    assert report["evolution_steps"] <= 5, report["evolution_steps"]


def independent_f1(rows, predictions, labels=None):
    from sklearn.datasets import load_wine
    from sklearn.metrics import f1_score

    assert [item["row_id"] for item in predictions] == rows
    if labels is None:
        labels = load_wine().target[rows]
    return f1_score(labels, [item["label"] for item in predictions], average="weighted")


def verify_run(report, *, require_new_pipeline=False, frozen=None):
    validate_counts(report)
    manifest = report["manifest"]
    splits = manifest["splits"]
    assert sorted(sum(splits.values(), [])) == list(range(manifest.get("n_rows", 178)))
    validation_targets = None
    if frozen is None:
        assert [len(splits[key]) for key in ("train", "validation", "test")] == [106, 36, 36]
    else:
        assert all(manifest[key] == value for key, value in frozen.manifest.items())
        assert manifest["frozen_at_unix_ns"] < report["search_started_unix_ns"]
        _, development_targets = frozen.development()
        validation_targets = development_targets[splits["validation"]]
    records = report["evaluations"]
    assert all("holdout_opened_unix_ns" not in entry for entry in records)
    scored = [entry for entry in records if "fitness" in entry]
    for entry in scored:
        assert entry["fit_started"] and entry["fit_completed"], entry
        assert entry["fit_rows"] == splits["train"]
        assert entry["score_rows"] == splits["validation"]
        f1 = independent_f1(splits["validation"], entry["predictions"], validation_targets)
        assert abs(entry["fitness"] + f1) <= TOLERANCE, (entry["fitness"], f1)
    if require_new_pipeline:
        assert report["implementation"] == "rust" and report["manifest"]["search_seed"] == 1
        assert not report["interruption"], report["interruption"]
        initial = report["manifest"]["starting_graphs"]
        assert [graph_key(entry["graph"]) for entry in records[:2]] == list(map(graph_key, initial))
        initial_graphs = set(map(graph_key, initial))
        novel = [
            entry for entry in scored
            if entry["parent_id"] is not None and graph_key(entry["graph"]) not in initial_graphs
        ]
        assert novel, "No Rust-generated pipeline outside the initial population was fitted by FEDOT"
        entry = novel[0]
        assert entry["parent_id"] < entry["id"] and entry["generation"] > 0
        assert "fitness" in records[entry["parent_id"]]
        print(f"Rust offspring {entry['id']} (parent {entry['parent_id']}) "
              f"fit and scored by FEDOT with validation F1 {-entry['fitness']:.9f}")

    winner = report["winner"]
    if winner is None:
        assert not scored or report["interruption"]
        assert report["refit"] is None
        return
    selected = min(scored, key=lambda row: (row["fitness"], row["id"]))
    assert winner["id"] == selected["id"] and winner["fitness"] == selected["fitness"]
    assert graph_key(winner["graph"]) == graph_key(selected["graph"])
    refit = report["refit"]
    assert refit["id"] == winner["id"] and graph_key(refit["graph"]) == graph_key(winner["graph"])
    if "error" in refit and not require_new_pipeline:
        return
    assert refit["fit_started"] and refit["fit_completed"], refit
    assert refit["fit_rows"] == sorted(splits["train"] + splits["validation"])
    assert refit["score_rows"] == splits["test"]
    test_targets = None
    if frozen is not None:
        assert report["search_started_unix_ns"] < report["winner_selected_unix_ns"]
        assert report["winner_selected_unix_ns"] < refit["holdout_opened_unix_ns"]
        _, test_targets = frozen.partition("test")
    f1 = independent_f1(splits["test"], refit["predictions"], test_targets)
    assert abs(refit["test_f1"] - f1) <= TOLERANCE
    print(f"Winner {winner['id']} refit on {len(refit['fit_rows'])} rows. "
          f"Validation F1 {-winner['fitness']:.9f}, test F1 {f1:.9f} from {len(refit['predictions'])} rows.")


def direct_fedot(evaluator, graph):
    from dataclasses import replace

    from fedot.core.data.merge.data_merger import DataMerger
    from fedot.core.data.tensor_data.tensor_data import TensorData
    from fedot.core.pipelines.node import PipelineNode
    from fedot.core.pipelines.pipeline import Pipeline
    from fedot.core.pipelines.verification import verify_pipeline
    from fedot.core.repository.dataset_types import DataTypesEnum

    from evaluator import FIT_SEED

    random.seed(FIT_SEED)
    evaluator.np.random.seed(FIT_SEED)
    evaluator.torch.random.default_generator.manual_seed(FIT_SEED)
    preprocessor, classifier = json.loads(graph_key(graph))
    prep = PipelineNode(preprocessor["name"], content=preprocessor)
    model = PipelineNode(classifier["name"], content=classifier, nodes_from=[prep])
    pipeline = Pipeline(model)
    assert verify_pipeline(pipeline, task_type=evaluator.task.task_type, raise_on_failure=True)
    pipeline.replace_n_jobs_in_nodes(1)
    assert not pipeline.is_fitted
    fit_rows, score_rows = evaluator.splits["train"], evaluator.splits["validation"]
    fitted_prep, output = prep.operation.fit(prep.parameters, evaluator.inputs(fit_rows, True))
    fitted_model, _ = model.operation.fit(model.parameters, DataMerger.get([output]).merge())
    if "C" in model.parameters:
        assert fitted_model.get_params()["C"] == model.parameters["C"]
    inputs = evaluator.inputs(score_rows, False)
    assert inputs.target is None
    outputs = prep.operation.predict(fitted_prep, inputs, params=prep.parameters)
    result = model.operation.predict(
        fitted_model, DataMerger.get([outputs]).merge(),
        params=model.parameters, output_mode=evaluator.metric.output_mode,
    )
    labels = dict(zip(result.idx.tolist(), result.predict.reshape(-1).tolist(), strict=True))
    assert sorted(labels) == score_rows
    predictions = [{"row_id": row, "label": labels[row]} for row in score_rows]
    reference = TensorData(
        features=evaluator.torch.as_tensor(inputs.features),
        target=evaluator.torch.as_tensor(evaluator.targets[score_rows]),
        idx=evaluator.np.asarray(score_rows), task=evaluator.task, data_type=DataTypesEnum.tabular,
    )
    predicted = replace(reference, target=None, predict=evaluator.torch.as_tensor(list(labels[row] for row in score_rows)))
    return evaluator.metric.metric(reference, predicted), predictions


def verify_batch(report, fedot_root, golem_root):
    from evaluator import Evaluator

    with tempfile.TemporaryDirectory(prefix="fedot-direct-") as directory:
        evaluator = Evaluator(fedot_root, golem_root, Path(directory))
        assert report["manifest"]["dataset_sha256"] == evaluator.manifest["dataset_sha256"]
        assert report["manifest"]["splits"] == evaluator.splits
        valid = [item for item in report["evaluations"] if "fitness" in item]
        assert len(valid) == 4
        for item in valid:
            assert graph_key(item["graph"]) == graph_key(item["restored_graph"])
            fitness, predictions = direct_fedot(evaluator, item["graph"])
            assert abs(fitness - item["fitness"]) <= TOLERANCE
            assert predictions == item["predictions"]
        assert valid[0]["restored_graph"]["nodes"][1]["params"] == {"C": 0.75}
        invalid, failed = report["evaluations"][4:]
        assert invalid["error"]["stage"] == "validation" and not invalid["fit_started"]
        assert "Root operation is not a model" in invalid["error"]["message"]
        assert failed["error"]["stage"] == "fit" and not failed["fit_completed"]
        assert [item["id"] for item in report["evaluations"]] == list(range(6))
        print("Four fixed graphs match direct FEDOT labels and F1. The mixed batch preserves both staged failures.")


def verify_repeat(first, repeated):
    for key in ("counts", "evolution_steps", "stop_reason", "generations", "rejected_graphs"):
        assert first[key] == repeated[key], key
    for left, right in zip(first["evaluations"], repeated["evaluations"], strict=True):
        assert graph_key(left["graph"]) == graph_key(right["graph"])
        for key in ("id", "parent_id", "generation", "error", "predictions"):
            assert left.get(key) == right.get(key), key
        if "fitness" in left:
            assert abs(left["fitness"] - right["fitness"]) <= TOLERANCE
    assert first["winner"]["id"] == repeated["winner"]["id"]
    assert graph_key(first["winner"]["graph"]) == graph_key(repeated["winner"]["graph"])


def compare(directory, output, frozen=None):
    common = ("fedot_revision", "golem_revision", "irongolem_revision", "irongolem_dirty", "host",
              "python", "python_executable", "dependencies", "dataset_sha256", "split_seeds", "splits",
              "operation_groups", "starting_graphs", "model_settings", "fit_seed", "backend",
              "workers", "threads", "max_attempts", "max_steps")
    runs = {f"{driver}-{seed}": load_report(directory / f"{driver}-{seed}.json")
            for driver in ("rust", "golem") for seed in range(1, 4)}
    rust_first = runs["rust-1"]
    repeat = load_report(directory / "rust-1-repeat.json")
    verify_repeat(rust_first, repeat)
    phase_keys = (
        "evolution_seconds", "exchange_seconds", "fit_seconds", "score_seconds",
        "evaluation_other_seconds", "dispatcher_other_seconds", "search_other_seconds",
        "unclassified_exchange_seconds",
    )
    summary = [
        f"# Pinned {frozen.manifest['dataset'] if frozen else 'Wine'} classification comparison", "",
        "The three seeds use the same host, source pins, split assignments, model settings and CPU limits.",
        "Rust seed 1 reproduced the normalized sequence, fitness, counts and winner.", "",
        "| Run | Stop | Steps | Attempts | Success | Failed | Reused | Fits started | Fits completed | Winner | Validation F1 | Test F1 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |",
    ]
    if frozen is not None:
        counts = ", ".join(f"{len(rows):,} {name}" for name, rows in frozen.manifest["splits"].items())
        summary[5:5] = [
            f"The frozen split contains {counts} rows.",
            "The verification checks split creation, search start, winner selection and test-file opening in that order.",
            f"[Dataset source]({frozen.manifest['source']})",
            "",
        ]
    phases = [
        "", "## Time in seconds", "",
        "| Run | Startup | Search | Evolution | Request exchange | FEDOT fit | FEDOT score | Other evaluation | Other dispatch | Other search | Unclassified exchange | Final fit | Final score | Final total |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    policy = ["", "## Search policies and fit counts", ""]
    curves = ["", "## Best validation F1 by attempt and elapsed search time", ""]

    def display(value):
        return "—" if value is None else f"{value:.6f}"

    fits = {}
    for name, run in (runs | {"rust-1-repeat": repeat}).items():
        manifest = run["manifest"]
        assert all(manifest[key] == rust_first["manifest"][key] for key in common), name
        assert manifest["search_seed"] == int(name.split("-")[1]), name
        verify_run(run, frozen=frozen)
        timings = run["timings"]
        assert all(value is None or math.isfinite(value) and value >= 0
                   for value in timings.values()), name
        assert abs(sum(timings.get(key, 0) for key in phase_keys) - timings["search_seconds"]) <= 1e-5, name
        counts = run["counts"]
        fits[name] = (
            sum(row.get("fit_started") is True for row in run["evaluations"]),
            sum(row.get("fit_completed") is True for row in run["evaluations"]),
            sum(row.get("fit_started") is None for row in run["evaluations"]),
        )
        started, completed, unknown = fits[name]
        winner, refit = run["winner"], run["refit"]
        winner_name = " → ".join(node["name"] for node in json.loads(graph_key(winner["graph"]))) if winner else "—"
        values = [run["stop_reason"], run["evolution_steps"], counts["attempted"],
                  counts["successful"], counts["failed"], counts["reused"],
                  f"{started} + {unknown} unknown" if unknown else started, completed, winner_name,
                  display(-winner["fitness"] if winner else None),
                  display(refit.get("test_f1") if refit else None)]
        summary.append(f"| [{name}]({name}.json) | " + " | ".join(map(str, values)) + " |")
        time_keys = ("startup_seconds", "search_seconds", *phase_keys, "final_refit_seconds",
                     "final_score_seconds", "final_wall_seconds")
        phases.append(f"| {name} | " + " | ".join(display(timings.get(key, 0.0)) for key in time_keys) + " |")
        curves.extend([f"### {name}", "", "| Attempt | Elapsed seconds | Best validation F1 |",
                       "| ---: | ---: | ---: |"])
        assert len(run["curve"]) == counts["attempted"]
        elapsed_times = [item["elapsed_search_seconds"] for item in run["curve"]]
        assert elapsed_times == sorted(elapsed_times)
        for step in run["curve"]:
            curves.append(f"| {step['attempt']} | {display(step['elapsed_search_seconds'])} | "
                          f"{display(step['best_validation_f1'])} |")
        curves.append("")
    for driver in ("rust", "golem"):
        policy.append(f"- **{driver}** {runs[f'{driver}-1']['manifest']['policy']}.")
    for seed in range(1, 4):
        rust, golem = fits[f"rust-{seed}"], fits[f"golem-{seed}"]
        relation = "match" if rust == golem else "differ"
        policy.append(f"- Seed {seed} fit counts {relation}. Rust started {rust[0]} and completed {rust[1]}. "
                      f"GOLEM started {golem[0]} and completed {golem[1]}.")
    policy.extend(["", "The timings describe the configured search paths. "
                   "The search policies and in-process versus pipe exchange affect the work each driver performs."])
    output.write_text("\n".join(summary + phases + policy + curves) + "\n")
    print(output)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("verify-run")
    run.add_argument("--report", type=Path, required=True)
    run.add_argument("--split-manifest", type=Path)
    batch = commands.add_parser("verify-batch")
    batch.add_argument("--fedot-root", type=Path, required=True)
    batch.add_argument("--golem-root", type=Path, required=True)
    batch.add_argument("--report", type=Path, required=True)
    comparison = commands.add_parser("compare")
    comparison.add_argument("--runs", type=Path, required=True)
    comparison.add_argument("--output", type=Path, required=True)
    comparison.add_argument("--split-manifest", type=Path)
    args = parser.parse_args()
    split_manifest = getattr(args, "split_manifest", None)
    frozen = FrozenSplit(split_manifest) if split_manifest is not None else None
    if args.command == "verify-run":
        verify_run(load_report(args.report), require_new_pipeline=True, frozen=frozen)
    elif args.command == "verify-batch":
        verify_batch(load_report(args.report), args.fedot_root, args.golem_root)
    else:
        compare(args.runs, args.output, frozen)


if __name__ == "__main__":
    main()
