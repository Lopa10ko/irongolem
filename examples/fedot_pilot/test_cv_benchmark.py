import json
import sys
import tempfile
import unittest
from contextlib import contextmanager, redirect_stdout
from copy import deepcopy
from importlib.metadata import version
from io import StringIO
from pathlib import Path
from statistics import mean
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from sklearn.metrics import f1_score

import cv_benchmark as benchmark
import cv_data
from evaluator import FEDOT_REVISION, FIT_SEED, GOLEM_REVISION, THREAD_VARS
from frozen_data import FrozenSplit, json_bytes, write_sealed_split
from graph_catalogue import build_catalogue, canonical_id


def row_labels(rows):
    return np.asarray(rows) % 3


def starter_labels(labels):
    return np.where(labels == 2, 1, labels)


class SuiteTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        base = Path(directory.name)
        suite, pins, seals = (base / name for name in ("suite", "pins", "seals"))
        for path in (suite, pins, seals):
            path.mkdir()
        self.args = SimpleNamespace(suite=suite, pins=pins, seal_root=seals, fedot_root=base, golem_root=base)
        catalogue = self.catalogue = build_catalogue()
        self.starter = catalogue["starters"][0]
        self.edit, self.winner = next(
            (edit, graph_id) for edit, neighbors in catalogue["neighbors"][self.starter].items()
            for graph_id in neighbors if graph_id not in catalogue["starters"]
        )
        catalogue_path = suite / "graph-catalogue.json"
        catalogue_path.write_bytes(json_bytes(catalogue) + b"\n")
        source_pins = {}
        for dataset in cv_data.DATASETS:
            dev, test = list(range(15)), list(range(15, 24))
            validation = [list(range(start, start + 3)) for start in range(0, 15, 3)]
            folds = [(sorted(set(dev) - set(rows)), rows) for rows in validation]
            assignment = json_bytes({"dataset": dataset, "test": test, "validation_folds": validation}) + b"\n"
            source_pins[dataset] = {"archive_sha256": cv_data.sha(dataset.encode()), "folds_sha256": cv_data.sha(assignment)}
            path = write_sealed_split(
                suite / dataset, np.arange(24, dtype=float).reshape(-1, 1), row_labels(range(24)),
                {"development": dev, "test": test},
                {"dataset": dataset.upper(), "dataset_id": dataset, "profile": cv_data.CV_PROFILE,
                 "dataset_sha256": source_pins[dataset]["archive_sha256"],
                 "folds_sha256": source_pins[dataset]["folds_sha256"],
                 "scikit_learn": version("scikit-learn"), "n_rows": 24, "n_classes": 3, "n_features": 1},
                groups=np.repeat(np.arange(1, 9), 3) if dataset == "har" else None,
            )
            path.with_name("folds.json").write_bytes(assignment)
            (suite / dataset / "sealed").rename(seals / dataset)
            split_manifest = FrozenSplit(path).manifest
            run_path = suite / dataset / "runs"
            run_path.mkdir()
            template = self.run_template(split_manifest, folds)
            for name, (driver, seed) in benchmark.SCHEDULE.items():
                template.update(implementation=driver)
                template["manifest"]["search_seed"] = seed
                benchmark.write_record(run_path / name, template)
        source_payload = json_bytes(source_pins)
        (pins / "sources.json").write_bytes(source_payload)
        hashes = (
            patch.object(cv_data, "SOURCES_SHA256", cv_data.sha(source_payload)),
            patch.object(benchmark, "CATALOGUE_SHA256", benchmark.digest(catalogue_path)),
        )
        for matching_hash in hashes:
            matching_hash.start()
            self.addCleanup(matching_hash.stop)

    def run_template(self, manifest, folds):
        catalogue = self.catalogue
        expected = benchmark.fold_manifest(folds)
        representative = np.arange(3)
        starter_fitness = -float(f1_score(representative, starter_labels(representative), average="weighted"))
        rows = []
        for index, graph_id in enumerate(catalogue["starters"] + [self.winner] * 54):
            graph = catalogue["graphs"][graph_id]
            slots = []
            for fold in expected:
                labels = row_labels(fold["score_rows"])
                if index == 0:
                    predicted, fitness = starter_labels(labels), starter_fitness
                elif index < 6:
                    predicted, fitness = (labels + 1) % 3, 0.0
                else:
                    predicted, fitness = labels, -1.0
                slots.append({
                    **{key: value for key, value in fold.items() if key != "score_rows"},
                    "status": "scored", "root_fit_invoked": True, "node_fits": len(graph["nodes"]),
                    "fit_seconds": 0.1, "score_seconds": 0.01,
                    "fitness": fitness,
                    "labels": predicted.tolist(),
                })
            rows.append({
                "id": index, "graph_id": graph_id, "graph": graph, "parent_id": 0 if index >= 6 else None,
                "generation": index // 6, "edit": self.edit if index >= 6 else None,
                "elapsed_search_seconds": index // 6 + 1, "charged_slots": 5,
                "fitness": slots[0]["fitness"], "folds": slots,
            })
        return {
            "manifest": {
                **manifest, "fedot_revision": FEDOT_REVISION, "golem_revision": GOLEM_REVISION,
                "fit_budget": 300, "cv_folds": expected, "max_attempts": 60, "max_steps": 9,
                "fit_seed": FIT_SEED, "backend": "cpu", "workers": 1,
                "threads": dict.fromkeys(THREAD_VARS, 1) | {"torch": 1, "torch_interop": 1},
                "operation_groups": [["scaling", "normalization", "poly_features"], ["logit", "knn"]],
                "starting_graphs": [catalogue["graphs"][graph_id] for graph_id in catalogue["starters"]],
                "model_settings": "pinned operation defaults",
                "catalogue_sha256": cv_data.sha(json_bytes(catalogue) + b"\n"),
                **dict.fromkeys(benchmark.ENVIRONMENT, "synthetic"),
            },
            "stop_reason": "evaluation_limit", "evolution_steps": 9, "interruption": None, "refit": None,
            "search_started_unix_ns": manifest["frozen_at_unix_ns"] + 1,
            "winner_selected_unix_ns": manifest["frozen_at_unix_ns"] + 2,
            "counts": {"attempted": 60, "successful": 60, "failed": 0, "reused": 2,
                       "charged_slots": 300, "root_fit_invocations": 300, "unknown_root_fits": 0},
            "evaluations": rows, "winner": {key: rows[6][key] for key in ("id", "graph_id", "graph", "fitness")},
            "batches": [{"ids": list(range(start, start + 6)), "elapsed_search_seconds": start // 6 + 1}
                        for start in range(0, 60, 6)],
        }

    def run_path(self, dataset="har", name="rust-1.json"):
        return self.args.suite / dataset / "runs" / name

    def freeze(self):
        with redirect_stdout(StringIO()):
            benchmark.freeze(self.args)
        return benchmark.read_record(self.args.suite / "selection.json")

    def read_report(self):
        with redirect_stdout(StringIO()):
            benchmark.compare(self.args)
        return (self.args.suite / "comparison.md").read_text()

    def test_freeze_validates_schedule_folds_ledger_labels_and_earliest_tie(self):
        run_path = self.run_path()
        valid_bytes = run_path.read_bytes()
        run_path.unlink()
        with self.assertRaisesRegex(ValueError, "exactly the 20"):
            self.freeze()
        run_path.write_bytes(valid_bytes)
        for key, value, message in (
            ("root_fit_invocations", 299, "fit ledger"),
            ("fitness", -0.75, "pooled F1"),
            ("fit_rows_sha256", "0" * 64, "fold provenance"),
            ("catalogue_sha256", "0" * 64, "benchmark manifest"),
            ("id", 7, "earliest best"),
        ):
            with self.subTest(key=key):
                run = json.loads(valid_bytes)
                field = {
                    "root_fit_invocations": run["counts"], "fitness": run["evaluations"][6],
                    "fit_rows_sha256": run["evaluations"][6]["folds"][0],
                    "catalogue_sha256": run["manifest"], "id": run["winner"],
                }[key]
                field[key] = value
                run_path.write_bytes(json_bytes(run))
                with self.assertRaisesRegex(ValueError, message):
                    self.freeze()
        run_path.write_bytes(valid_bytes)
        require_no_sealed = all(not (self.args.suite / dataset / "sealed").exists() for dataset in cv_data.DATASETS)
        self.assertTrue(require_no_sealed)
        selection = self.freeze()
        self.assertEqual(selection["datasets"]["har"]["starter"]["graph_id"], self.starter)
        self.assertEqual(selection["datasets"]["har"]["runs"]["rust-1.json"]["winner"]["id"], 6)
        self.assertEqual(sum(len(ds["runs"]) for ds in selection["datasets"].values()), 40)

    def test_score_rejects_input_changes_before_refit_or_test_access(self):
        self.freeze()
        for path in (
            self.run_path("students", "golem-10.json"), self.args.suite / "selection.json",
            self.args.suite / "graph-catalogue.json", self.args.suite / "har/development/folds.json",
            self.args.suite / "har/development/split.json", self.args.suite / "students/development/development.npz",
        ):
            with self.subTest(path=path):
                original = path.read_bytes()
                path.write_bytes(original + b" ")
                with patch.object(benchmark, "Evaluator") as evaluator, patch.object(
                    benchmark, "open_holdout"
                ) as features, patch.object(benchmark, "open_labels") as labels:
                    with self.assertRaises(ValueError):
                        benchmark.score(self.args)
                    evaluator.assert_not_called()
                    features.assert_not_called()
                    labels.assert_not_called()
                path.write_bytes(original)

    @contextmanager
    def stub_scorer(self, *, gains=None, failures=()):
        gains = dict.fromkeys(cv_data.DATASETS, "gain") if gains is None else gains
        visits = []
        starter = self.starter

        class DummyEvaluator:
            np = np
            features = np.array([0.0])

            def __init__(self, _fedot, _golem, _cache, split_path, *, branching):
                assert branching
                self.frozen = FrozenSplit(split_path)
                self.dataset = self.frozen.manifest["dataset_id"]

            @contextmanager
            def fit_rng(self):
                yield

            def restore(self, graph):
                return self.dataset, canonical_id(graph), len(graph["nodes"])

            def inputs(self, rows, with_targets):
                assert rows == self.frozen.manifest["splits"]["development"]
                assert with_targets
                return SimpleNamespace(idx=rows, target=row_labels(rows))

            def input_data(self, rows, features, targets):
                assert targets is None and np.array_equal(np.asarray(rows), features[:, 0])
                return SimpleNamespace(idx=rows, target=targets)

            def measure(self, data, targets, labels):
                assert data.target is None
                return -float(f1_score(targets, labels, average="weighted"))

        class DummyExecution:
            def __init__(self, pipeline):
                self.dataset, self.graph, self.n_nodes = pipeline
                self.root_fit_invoked = False
                self.node_fits = self.node_predictions = 0

            def execute(self, data, *, fitting):
                stage = "refit" if fitting else "predict"
                visits.append((stage, self.dataset, self.graph))
                if fitting:
                    assert data.target is not None
                    self.root_fit_invoked = True
                    self.node_fits = self.n_nodes
                else:
                    assert data.target is None
                    self.node_predictions = self.n_nodes
                if (stage, self.dataset, self.graph) in failures:
                    raise RuntimeError(f"synthetic {stage} failure")
                labels = row_labels(data.idx)
                if self.graph == starter or gains[self.dataset] == "tie":
                    labels = starter_labels(labels)
                elif gains[self.dataset] == "loss":
                    labels = (labels + 1) % 3
                return SimpleNamespace(idx=data.idx, predict=labels)

        read_features, read_labels = benchmark.open_holdout, benchmark.open_labels

        def features(directory, *args):
            refits = benchmark.read_record(self.args.suite / benchmark.REFITS)["datasets"]
            self.assertEqual(set(refits), set(cv_data.DATASETS))
            self.assertTrue(all(entry["graphs"] for entry in refits.values()))
            visits.append(("features", directory.name))
            return read_features(directory, *args)

        def labels(directory, *args):
            predictions = benchmark.read_record(self.args.suite / benchmark.PREDICTIONS)["datasets"]
            self.assertEqual(set(predictions), set(cv_data.DATASETS))
            self.assertTrue(all(entry["graphs"] for entry in predictions.values()))
            visits.append(("labels", directory.name))
            return read_labels(directory, *args)

        with (patch.object(benchmark, "Evaluator", DummyEvaluator),
              patch.dict(sys.modules, {"dag_evaluator": SimpleNamespace(DagExecution=DummyExecution)}),
              patch("threadpoolctl.threadpool_info", return_value=[{"internal_api": "fixture", "num_threads": 1}]),
              patch.object(benchmark, "open_holdout", features),
              patch.object(benchmark, "open_labels", labels), redirect_stdout(StringIO())):
            yield visits

    def test_score_persists_both_datasets_before_label_access_and_rechecks_evidence(self):
        self.freeze()
        with self.stub_scorer() as visits:
            benchmark.score(self.args)
        self.assertEqual([stage for stage, *_ in visits], [
            "refit", "refit", "refit", "refit", "features", "predict", "predict",
            "features", "predict", "predict", "labels", "labels",
        ])
        self.assertEqual(len(set(visits)), len(visits))
        report = self.read_report()
        self.assertEqual(report.count("Eligible pairs **10/10**"), 2)
        for driver in benchmark.DRIVERS:
            self.assertIn(f"{driver} **reliable**", report)
        path = self.args.suite / benchmark.SCORES
        contents = benchmark.read_record(path)
        edited = deepcopy(contents)
        edited["datasets"]["har"]["labels_opened_unix_ns"] = edited["events"]["refits_persisted_unix_ns"]
        path.write_bytes(json_bytes(edited))
        with self.assertRaisesRegex(ValueError, "phase order"):
            self.read_report()
        contents["datasets"]["har"]["graphs"][self.winner]["test_f1"] = 0
        path.write_bytes(json_bytes(contents))
        with self.assertRaisesRegex(ValueError, "test F1 disagrees"):
            self.read_report()

    def test_shorter_pair_failed_test_and_single_dataset_gain(self):
        path = self.run_path("students", "rust-1.json")
        run = benchmark.read_record(path)
        run.update(stop_reason="generation_limit", evaluations=run["evaluations"][:54], batches=run["batches"][:9])
        run["counts"].update(attempted=54, successful=54, charged_slots=270, root_fit_invocations=270)
        path.write_bytes(json_bytes(run))
        self.freeze()
        with self.stub_scorer(failures=[("predict", "students", self.winner)]):
            benchmark.score(self.args)
        report = self.read_report()
        self.assertIn("Eligible pairs **10/10**", report)
        self.assertIn("Eligible pairs **0/10**", report)
        self.assertIn("rust incomplete fit work", report)
        self.assertIn("synthetic predict failure", report)
        self.assertEqual(report.count("**unestablished** (students has incomplete pairs)"), 2)

    def test_complete_pairs_with_a_gain_on_only_one_dataset(self):
        self.freeze()
        with self.stub_scorer(gains={"har": "gain", "students": "tie"}):
            benchmark.score(self.args)
        report = self.read_report()
        self.assertEqual(report.count("Eligible pairs **10/10**"), 2)
        self.assertEqual(report.count("10 ties"), 2)
        self.assertEqual(report.count("**unestablished** (students lower bound is at or below zero)"), 2)

    def test_failed_or_disagreeing_starters_leave_dataset_unavailable(self):
        startup_path = self.run_path("har", "golem-2.json")
        original = benchmark.read_record(startup_path)
        startup = {
            "implementation": "golem", "stop_reason": "evaluator_startup_failed", "interruption": "fixture",
            "evolution_steps": 0, "evaluations": [], "counts": dict.fromkeys(original["counts"], 0),
            "winner": None, "refit": None,
            "manifest": {key: original["manifest"][key] for key in (
                "dataset_id", "frozen_split_sha256", "folds_sha256", "profile", "search_seed",
                "catalogue_sha256", "fit_budget",
            )},
        }
        startup_path.write_bytes(json_bytes(startup))
        for dataset in cv_data.DATASETS:
            path = self.run_path(dataset)
            run = benchmark.read_record(path)
            row = run["evaluations"][0]
            if dataset == "har":
                slots = row["folds"]
                for index, slot in enumerate(slots):
                    del slot["fitness"], slot["labels"]
                    slot.update(status="failed" if index == 0 else "skipped", root_fit_invoked=index == 0,
                                node_fits=slot["node_fits"] if index == 0 else 0)
                slots[0]["error"] = row["error"] = {"stage": "fit", "message": "synthetic fold failure"}
                del row["fitness"]
                run["counts"].update(successful=59, failed=1, root_fit_invocations=296)
            else:
                for slot in row["folds"]:
                    slot.update(labels=[0, 1, 2], fitness=-1.0)
                row["fitness"] = -1.0
                run["winner"] = {key: row[key] for key in ("id", "graph", "graph_id", "fitness")}
            path.write_bytes(json_bytes(run))
        selection = self.freeze()["datasets"]
        self.assertIsNone(selection["har"]["starter"])
        self.assertIn("missing or failed starters", selection["har"]["starter_unavailable"])
        self.assertIn("golem-2.json", selection["har"]["starter_unavailable"])
        self.assertIsNone(selection["students"]["starter"])
        self.assertIn("inconsistent scores", selection["students"]["starter_unavailable"])
        with self.stub_scorer(failures=[("refit", "har", self.winner)]) as visits:
            benchmark.score(self.args)
        self.assertNotIn(("predict", "har", self.winner), visits)
        report = self.read_report()
        self.assertIn("synthetic refit failure", report)
        self.assertEqual(report.count("Shared best starter unavailable"), 2)

    def test_interrupted_slots_and_matched_checkpoints(self):
        run = benchmark.read_record(self.run_path())
        for row in run["evaluations"][-6:]:
            del row["fitness"]
            row["error"] = {"stage": "dispatch", "message": "synthetic interruption"}
            row["folds"] = [{"fold": fold, "status": "interrupted", "root_fit_invoked": None} for fold in range(5)]
        run.update(stop_reason="evaluator_interrupted", interruption="synthetic interruption",
                   winner=None, winner_selected_unix_ns=None)
        run["counts"].update(root_fit_invocations=270, unknown_root_fits=30, failed=6, successful=54)
        self.run_path().write_bytes(json_bytes(run))
        isolated = self.run_path("har", "rust-2.json")
        complete_run = benchmark.read_record(isolated)
        last = deepcopy(run["evaluations"][-1])
        last["error"]["stage"] = "exchange"
        complete_run["evaluations"][-1] = last
        complete_run["counts"].update(root_fit_invocations=295, unknown_root_fits=5, failed=1, successful=59)
        isolated.write_bytes(json_bytes(complete_run))
        selection = self.freeze()["datasets"]
        self.assertIsNone(selection["har"]["runs"]["rust-1.json"]["winner"])
        self.assertEqual(selection["har"]["runs"]["rust-2.json"]["winner"]["id"], 6)
        self.assertEqual(benchmark.checkpoint(run, 240), (240, 0, 1.0, 8))
        self.assertEqual(benchmark.checkpoint(run, 300), (270, 30, None, None))
        self.assertEqual(benchmark.checkpoint(run, 25), (25, 0, 0.5555555555555555, None))


class BootstrapTest(unittest.TestCase):
    def test_exact_ties_with_the_full_replicate_count(self):
        targets = [0, 0, 1, 2, 0, 1, 1, 2, 2]
        predictions = {"starter": starter_labels(np.asarray(targets))}
        pairs = [dict.fromkeys(benchmark.DRIVERS, "starter")] * 10
        with patch.object(np, "quantile", wraps=np.quantile) as quantile:
            bounds = benchmark.paired_bounds(targets, predictions, "starter", pairs,
                                             groups=[11, 11, 11, 2, 2, 2, 2, 53, 53])
        self.assertEqual(bounds, {"rust": 0.0, "golem": 0.0})
        self.assertEqual(quantile.call_count, 2)
        for call in quantile.call_args_list:
            self.assertEqual(len(call.args[0]), 10000)
            self.assertEqual(call.args[1], 0.0125)
            self.assertEqual(call.kwargs["method"], "linear")

    def test_draws_match_independent_grouped_and_stratified_resampling(self):
        targets = np.array([0, 0, 1, 2, 0, 1, 1, 2, 2])
        predictions = {
            "starter": starter_labels(targets), "good": targets.copy(), "weak": (targets + 1) % 3,
            "mixed": np.array([0, 1, 1, 0, 0, 2, 1, 2, 2]),
        }
        pairs = [{"rust": "good", "golem": "weak"}, {"rust": "mixed", "golem": "good"},
                 {"rust": "mixed", "golem": "starter"}]
        for groups in (None, np.array([11, 11, 11, 2, 2, 2, 2, 53, 53])):
            with self.subTest(groups=groups):
                rng = np.random.default_rng(104729)
                oracle = {driver: [] for driver in benchmark.DRIVERS}
                for _ in range(41):
                    seeds = rng.choice(len(pairs), len(pairs), replace=True)
                    if groups is None:
                        rows = np.concatenate([
                            rng.choice(bucket, len(bucket), replace=True)
                            for bucket in [np.flatnonzero(targets == cls) for cls in sorted(set(targets))]
                        ])
                    else:
                        distinct = sorted(set(groups))
                        rows = np.concatenate([np.flatnonzero(groups == group)
                                               for group in rng.choice(distinct, len(distinct), replace=True)])
                    f1 = {graph: f1_score(targets[rows], pred[rows], average="weighted", zero_division=0)
                          for graph, pred in predictions.items()}
                    for driver in benchmark.DRIVERS:
                        oracle[driver].append(mean(f1[pairs[index][driver]] for index in seeds) - f1["starter"])
                actual = benchmark.paired_bounds(targets, predictions, "starter", pairs, groups=groups, replicates=41)
                for driver in benchmark.DRIVERS:
                    self.assertAlmostEqual(actual[driver], float(np.quantile(oracle[driver], 0.0125, method="linear")))

    def test_adjusted_bounds_require_complete_positive_results_on_both_datasets(self):
        both = {"har": {"rust": 0.1, "golem": 0.2}, "students": {"rust": 0.2, "golem": 0.1}}
        self.assertEqual(benchmark.reliable(both), {"rust": True, "golem": True})
        for result in (0.0, -0.01, None):
            both["students"]["rust"] = result
            self.assertEqual(benchmark.reliable(both), {"rust": False, "golem": True})
        both["students"] = {}
        self.assertEqual(benchmark.reliable(both), {"rust": False, "golem": False})


if __name__ == "__main__":
    unittest.main()
