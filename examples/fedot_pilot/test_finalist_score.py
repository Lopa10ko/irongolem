import sys
import tempfile
import unittest
from contextlib import contextmanager, redirect_stdout
from io import StringIO
from pathlib import Path
from statistics import median
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

import cv_benchmark as cv
import finalist_score as finalist
from branching_benchmark import fmt
from cv_data import FINALIST_DATASETS


class ScoringTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.suite, self.reserve, self.holdout = (root / name for name in ("suite", "reserve", "holdout"))
        self.suite.mkdir()
        self.args = SimpleNamespace(suite=self.suite, holdout_root=self.holdout, reserve_root=self.reserve,
                                    fedot_root=None, golem_root=None)
        self.splits = {}
        self.runtime = dict.fromkeys(cv.ENVIRONMENT, "fixture") | {
            "python": "3.10.18 fixture", "dependencies": ["scikit-learn==1.6.1", "numpy==1.26.4"],
        }
        self.selection = {"frozen_at_unix_ns": 1, "datasets": {}}
        for dataset in FINALIST_DATASETS:
            work = self.holdout / dataset
            work.mkdir(parents=True)
            rows = [4, 5, 6, 7]
            x, y = work / "test-features.npz", work / "test-labels.npz"
            np.savez_compressed(x, rows=rows, features=np.array(rows).reshape(-1, 1))
            np.savez_compressed(y, rows=rows, targets=[0, 1, 0, 1], groups=[0, 0, 4, 4])
            split = SimpleNamespace(path=self.suite / dataset / "split.json", manifest={
                "dataset_id": dataset, "dataset": dataset, "n_features": 1, "n_classes": 2,
                "splits": {"development": [0, 2], "confirmation": [1, 3], "test": rows},
                "partition_sha256": {"test_features": cv.digest(x), "test_labels": cv.digest(y)},
            })
            self.splits[dataset] = split
            self.selection["datasets"][dataset] = {"starter": {"graph_id": "start"}, "runtime": self.runtime,
                                                  "runs": {"rust-1.json": {"winner": {"graph_id": "final"}}}}
        self.catalogue = {"graphs": {"start": {"nodes": [0]}, "final": {"nodes": [1]}}}
        self.receipt = "a" * 64

    @contextmanager
    def scorer(self, *, corrupt=None, failed_fit=None):
        fixture = self
        visits = []

        class Evaluator:
            np = np

            def __init__(self, _fedot, _golem, _cache, split_path, *, branching):
                self.dataset = split_path.parent.name
                self.frozen = fixture.splits[self.dataset]
                self.manifest = fixture.runtime
                self.features = np.full((8, 1), np.nan)
                self.targets = np.full(8, -1, dtype=int)
                self.features[[0, 2], 0] = [0, 2]
                self.targets[[0, 2]] = 0

            @contextmanager
            def fit_rng(self):
                yield

            def restore(self, graph):
                return self.dataset, graph["nodes"][0]

            def inputs(self, rows, fitting):
                fixture.assertTrue(fitting)
                fixture.assertEqual(rows, [0, 1, 2, 3])
                np.testing.assert_array_equal(self.features[rows, 0], rows)
                np.testing.assert_array_equal(self.targets[rows], np.array(rows) % 2)
                return SimpleNamespace(idx=rows, target=self.targets[rows])

            def input_data(self, rows, features, targets):
                fixture.assertIsNone(targets)
                np.testing.assert_array_equal(features[:, 0], rows)
                return SimpleNamespace(idx=rows, target=None)

            def measure(self, data, targets, labels):
                fixture.assertIsNone(data.target)
                return -cv.f1_for(targets, labels, 2)

        class DagExecution:
            def __init__(self, pipeline):
                self.dataset, self.kind = pipeline
                self.node_fits = self.node_predictions = 0
                self.root_fit_invoked = False

            def execute(self, data, *, fitting):
                visits.append(("refit" if fitting else "predict", self.dataset, self.kind))
                if fitting:
                    self.node_fits = 1
                    self.root_fit_invoked = True
                    if failed_fit == (self.dataset, self.kind):
                        raise RuntimeError("fixture failed refit")
                else:
                    self.node_predictions = 1
                labels = np.array(data.idx) % 2
                return SimpleNamespace(idx=data.idx, predict=labels if self.kind else 1 - labels)

        def read_confirmation(root, manifest):
            fixture.assertEqual(root, fixture.reserve)
            dataset = manifest["dataset_id"]
            visits.append(("confirmation", dataset))
            if dataset == corrupt:
                raise ValueError("Changed reserved development partition")
            return np.array([[1], [3]]), np.array([1, 1])

        original_features, original_labels = cv.open_holdout, cv.open_labels

        def read_features(path, *args):
            fixture.assertEqual(path.parent, fixture.holdout)
            fits = cv.read_record(fixture.suite / cv.REFITS)["datasets"]
            fixture.assertEqual(set(fits), set(FINALIST_DATASETS))
            visits.append(("features", path.name))
            return original_features(path, *args)

        def read_labels(path, *args):
            fixture.assertEqual(path.parent, fixture.holdout)
            predictions = cv.read_record(fixture.suite / cv.PREDICTIONS)["datasets"]
            fixture.assertEqual(set(predictions), set(FINALIST_DATASETS))
            visits.append(("labels", path.name))
            return original_labels(path, *args)

        with (patch.object(cv, "Evaluator", Evaluator), patch.object(cv, "open_holdout", read_features),
              patch.object(cv, "open_labels", read_labels),
              patch.dict(sys.modules, {"dag_evaluator": SimpleNamespace(DagExecution=DagExecution),
                                       "finalist_data": SimpleNamespace(open_confirmation=read_confirmation)}),
              redirect_stdout(StringIO())):
            yield visits

    def score(self):
        finalist.score(self.args, self.selection, self.receipt, self.splits, self.catalogue)

    def test_combined_refits_before_either_features_and_predictions_before_either_labels(self):
        failed = FINALIST_DATASETS[1]
        with self.scorer(failed_fit=(failed, 1)) as visits:
            self.score()
        self.assertEqual([step for step, *_ in visits], [
            "confirmation", "refit", "refit", "confirmation", "refit", "refit", "features", "predict", "predict",
            "features", "predict", "labels", "labels",
        ])
        scores, predictions = cv.verified_scores(self.suite, self.selection, self.receipt, self.splits)
        self.assertEqual(scores[FINALIST_DATASETS[0]]["graphs"]["final"]["test_f1"], 1.0)
        self.assertEqual(scores[failed]["groups"], [0, 0, 4, 4])
        self.assertEqual(scores[failed]["graphs"]["final"]["error"], predictions[failed]["graphs"]["final"]["error"])
        path = self.suite / cv.SCORES
        contents = cv.read_record(path)
        contents["datasets"][failed]["labels_opened_unix_ns"] = contents["events"]["refits_persisted_unix_ns"]
        path.unlink()
        cv.write_record(path, contents)
        with self.assertRaisesRegex(ValueError, "phase order"):
            cv.verified_scores(self.suite, self.selection, self.receipt, self.splits)

    def test_changed_reserved_data_for_second_dataset_keeps_both_holdouts_sealed(self):
        with self.scorer(corrupt=FINALIST_DATASETS[1]) as visits:
            with self.assertRaisesRegex(ValueError, "Changed reserved development partition"):
                self.score()
        self.assertFalse({"features", "predict", "labels"} & {row[0] for row in visits})
        self.assertFalse((self.suite / cv.REFITS).exists())


class ReportingTest(unittest.TestCase):
    def test_grouped_contrasts_use_paired_median_and_leave_unavailable_comparators_separate(self):
        catalogue = {"start": [0, 0, 0, 0], "good": [0, 1, 0, 1], "mixed": [0, 1, 1, 1], "bad": [1, 0, 1, 0]}
        targets = [0, 1, 0, 1]
        f1 = {gid: cv.f1_for(targets, labels, 2) for gid, labels in catalogue.items()}
        selected, splits, scores, predictions = {}, {}, {}, {}
        variant = ["bad", "mixed", "good"] * 3 + ["bad"]
        control = ["good", "bad", "mixed"] * 3 + ["bad"]
        paired = [f1[left] - f1[right] for left, right in zip(variant, control, strict=True)]
        self.assertNotEqual(median(paired), median([f1[gid] for gid in variant]) - median([f1[gid] for gid in control]))
        for dataset in FINALIST_DATASETS:
            splits[dataset] = SimpleNamespace(manifest={"dataset": dataset, "splits": {
                "development": [0, 1, 2, 3], "confirmation": [4, 5], "test": [6, 7, 8, 9],
            }})
            runs = {}
            scores[dataset] = {"targets": targets, "groups": [0, 0, 4, 4], "graphs": {
                gid: {"independent_test_f1": value} for gid, value in f1.items()
            }}
            predictions[dataset] = {"graphs": {gid: {"labels": labels} for gid, labels in catalogue.items()}}
            selected[dataset] = {"starter": {"graph_id": "start"}, "runs": runs}
            for seed in finalist.TRIALS:
                counts = dict.fromkeys((*finalist.COVERAGE, *finalist.WORK), 1)
                restarts = [{"seed": 5 * (seed - 1) + restart, "restart": restart, "counts": counts}
                            for restart in range(1, 6)]
                for arm, winner in (("confirmation", variant[seed - 1]), ("rust", control[seed - 1]),
                                    ("golem", "start"), ("provisional", "start")):
                    valid = not (dataset == FINALIST_DATASETS[1] and arm == "golem" and seed == 1)
                    run = runs[f"{arm}-{seed}.json"] = dict(winner={"graph_id": winner}, valid_timing=valid,
                                                            counts=counts, restarts=restarts)
                    if arm == "confirmation":
                        run["confirmation"] = dict(counts, shortlisted=4, fallback=True, reason="starter unavailable")
                    else:
                        run["checkpoints"] = {"300": counts}
        with patch.object(np, "quantile", wraps=np.quantile) as quantile:
            report = finalist.report({"datasets": selected}, "a" * 64, splits, scores, predictions)
        self.assertEqual(report.count(f"| Confirmation vs current Rust | 6 / 1 / 3 / 0 | +0.000000 / {fmt(median(paired), delta=True)}"), 2)
        self.assertIn("| Confirmation vs GOLEM | 6 / 0 / 3 / 1 |", report)
        self.assertEqual(quantile.call_count, 5)
        for query in quantile.call_args_list:
            self.assertEqual(len(query.args[0]), 10000)
            self.assertEqual(query.args[1], (0.05 / 12, 1 - 0.05 / 12))
        self.assertIn("CV fallback (starter unavailable)", report)
        self.assertEqual(report.count("| 10 | Current Rust | 5 | 50 |"), 2)


if __name__ == "__main__":
    unittest.main()
