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
from cv_data import BLOCKED_PROMOTIONS_MODE, FINALIST_DATASETS, QUALITY_GATE_DATASETS, QUALITY_GATE_MODE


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
    def test_blocked_report_counts_valid_blocks_without_accessing_holdout_scores(self):
        start = {"graph_id": "start", "fitness": -.7}
        below = {"graph_id": "below", "fitness": -.8}
        counts = dict.fromkeys(finalist.COVERAGE, 4)
        stages = {"attempted": 4, "successful": 4, "root_fit_invocations": 4, "scored_ids": [0, 3],
                  "shortlist_ns": 10, "elapsed_ns": 30}
        short = {"original_candidates": [{"cv_rank": n} for n in range(4)],
                 "candidates": [{"cv_rank": n} for n in (0, 1, 2, 12)],
                 "substitution": {"reason": "substituted", "below_margin_available": True,
                                  "displaced": "old", "replacement": "below"}}
        runs = {}
        for trial in finalist.TRIALS:
            left = below if trial <= 2 else start
            evidence = {"reserve-only": {"winner": left}, "cv-gated": {"winner": start},
                        "blocked": trial <= 2, "fallback": False,
                        "candidates": [{"id": 3, "passes_cv_margin": False, "has_reserve_improvement": trial <= 2}]}
            shared = dict(counts=counts, confirmation=stages, confirmation_sha256="same",
                          restarts=[dict(allocated_ns=60_000_000_000, elapsed_ns=60_000_000_000)] * 5,
                          shortlist_sha256="short", shortlist=short, valid_timing=trial != 2)
            runs[f"reserve-only-{trial}.json"] = shared | {"winner": left}
            runs[f"cv-gated-{trial}.json"] = shared | {"winner": start, "gate": evidence}
        selection = {"suite_profile": BLOCKED_PROMOTIONS_MODE, "cv_margin": "0.010", "datasets": {
            "fixture": {"inputs": {"dataset": "Fixture"}, "starter": start, "runs": runs}}}
        with tempfile.TemporaryDirectory() as folder, patch.object(finalist, "verified_scores") as scores:
            suite = Path(folder)
            finalist.compare(SimpleNamespace(suite=suite), selection, "digest", {})
            text = (suite / "comparison.md").read_text()
            scores.assert_not_called()
        self.assertIn("| Reserve-only winner blocked | 1 / 10 | 1 / 1 |", text)
        self.assertIn("| CV-gated minus reserve-only | — | 9 | -0.011111 / +0.000000 |", text)
        self.assertIn("Confirmed finalist root fits totaled 40 physically and 80", text)
        for run in runs.values():
            deltas = short["substitution"]
            deltas.update(reason="no_eligible_replacement", below_margin_available=False,
                          displaced=None, replacement=None)
            run["winner"] = start
            if "gate" in run:
                run["gate"].update(candidates=[], blocked=False)
                run["gate"]["reserve-only"]["winner"] = start
        self.assertIn("| Reserve-only winner blocked | 0 / 10 | unavailable |",
                      finalist.report_blocked_promotions(selection, "digest"))

    def test_quality_gate_reports_paired_effects_and_counts_shared_work_once(self):
        labels = {"start": [0, 0, 0, 0], "good": [0, 1, 0, 1], "same": [0, 1, 0, 1],
                  "mixed": [0, 1, 1, 1], "bad": [1, 0, 1, 0]}
        targets = labels["good"]
        f1 = {gid: cv.f1_for(targets, predicted, 2) for gid, predicted in labels.items()}
        split = SimpleNamespace(manifest={"dataset": "Grouped fixtures", "splits": {
            "development": [0, 1, 2, 3], "confirmation": [4, 5], "test": [6, 7, 8, 9],
        }})
        counts = dict.fromkeys((*finalist.COVERAGE, *finalist.WORK), 4)
        confirmation = counts | {"shortlisted": 4, "distinct_predictions": 3, "fallback": False,
                                 "reason": "driver_exit", "shortlist_ns": 1_000_000_000,
                                 "elapsed_ns": 10_000_000_000, "allocated_ns": 29_000_000_000}
        split_scores = {"targets": targets, "groups": [0, 0, 1, 1], "graphs": {
            gid: {"independent_test_f1": value} for gid, value in f1.items()
        }}
        split_predictions = {"graphs": {gid: {"labels": value} for gid, value in labels.items()}}
        runs = {}
        variant = ["bad", "mixed", "good"]*3 + ["same"]
        control = ["good", "bad", "mixed"]*3 + ["good"]
        paired = [f1[left] - f1[right] for left, right in zip(variant, control, strict=True)]
        self.assertNotEqual(median(paired), median([f1[gid] for gid in variant]) - median([f1[gid] for gid in control]))
        for trial, (old, new) in enumerate(zip(control, variant, strict=True), 1):
            decision = {"reserve-only": {"winner": {"graph_id": old}, "reason": "best_reserve"},
                        "cv-gated": {"winner": {"graph_id": new}, "reason": "eligible_challenger"},
                        "blocked": True, "fallback": False, "candidates": [{
                            "graph_id": old, "cv_f1_delta": -.02, "reserve_f1_delta": .1,
                            "passes_cv_margin": False, "eligible": False,
                        }]}
            restarts = [dict(restart=index, seed=5*(trial-1)+index, counts=counts, allocated_ns=60_000_000_000,
                             elapsed_ns=50_000_000_000, cleanup_ns=0) for index in range(1, 6)]
            for arm in finalist.GATE_POLICIES:
                run = dict(valid_timing=True, counts=counts, restarts=restarts, confirmation=confirmation,
                           confirmation_sha256=str(trial), winner=decision[arm]["winner"])
                if arm == "cv-gated":
                    run["gate"] = decision
                runs[f"{arm}-{trial}.json"] = run
        splits = dict.fromkeys(QUALITY_GATE_DATASETS, split)
        selection = {"suite_profile": QUALITY_GATE_MODE, "cv_margin": "0.010", "datasets": {
            dataset: {"starter": {"graph_id": "start"}, "runs": runs} for dataset in splits
        }}
        scores, predictions = dict.fromkeys(splits, split_scores), dict.fromkeys(splits, split_predictions)
        with patch.object(np, "quantile", wraps=np.quantile) as quantile:
            report = finalist.report(selection, "a"*64, splits, scores, predictions)
        self.assertEqual(report.count("| CV-gated vs reserve-only | 6 / 1 / 3 / 0 | "
                                      f"+0.000000 / {fmt(median(paired), delta=True)}"), 2)
        self.assertIn("| Physical | 6000.000000 | 600.000000 | 5000.000000 | 220.000000 | 80 | 80 | 80 | 80 |", report)
        self.assertIn("| Policy totals | 12000.000000 | 1200.000000 | 10000.000000 | 440.000000 | 160 | 160 | 160 | 160 |", report)
        self.assertIn("| 10 | `good` | `same` | yes | no | no | yes |", report)
        self.assertIn("The gate blocked 10 reserve winners, returning the starter in 0 trials", report)
        self.assertEqual(quantile.call_count, 2)
        for query in quantile.call_args_list:
            self.assertEqual(len(query.args[0]), 10000)
            self.assertEqual(query.args[1], (.05/4, 1-.05/4))

        missing = dict(split_scores["graphs"], same={"error": {"stage": "refit", "message": "fixture"}})
        scores[QUALITY_GATE_DATASETS[0]] = split_scores | {"graphs": missing}
        predictions[QUALITY_GATE_DATASETS[0]] = {"graphs": {gid: row for gid, row in split_predictions["graphs"].items()
                                                            if gid != "same"}}
        with patch.object(np, "quantile", wraps=np.quantile) as quantile:
            report = finalist.report(selection, "a"*64, splits, scores, predictions)
        self.assertEqual(quantile.call_count, 1)
        self.assertIn("| CV-gated vs reserve-only | 6 / 0 / 3 / 1 |", report)
        self.assertIn("| 10 | `good` | `same` | yes | no | no | unavailable |", report)
        self.assertIn("- Held-out graph `same` failed during refit (fixture).", report)

    def test_diversity_reports_whole_group_contrasts_and_keeps_failed_slots_visible(self):
        split = SimpleNamespace(manifest={"dataset": "Grouped fixtures", "splits": {
            "development": [0, 1, 2, 3], "confirmation": [4, 5], "test": [6, 7, 8, 9],
        }})
        targets = [0, 1, 0, 1]
        labels = {"start": [0, 0, 0, 0], "old": [0, 1, 1, 1], "new": targets, "same-vector": targets}
        scores = {"targets": targets, "groups": [0, 0, 1, 1], "graphs": {
            gid: {"independent_test_f1": cv.f1_for(targets, predicted, 2)} for gid, predicted in labels.items()
        }}
        predictions = {"graphs": {gid: {"labels": predicted} for gid, predicted in labels.items()}}
        runs = {}
        for trial in finalist.TRIALS:
            counts = dict.fromkeys((*finalist.COVERAGE, *finalist.WORK), 4)
            for arm, winner in (("existing", "old"), ("diversity", "new" if trial % 2 else "same-vector"),
                                ("rust", "start"), ("golem", "old"), ("provisional", "old")):
                run = runs[f"{arm}-{trial}.json"] = dict(winner={"graph_id": winner}, valid_timing=True, counts=counts)
                run["restarts"] = [dict(restart=r, seed=5*(trial-1)+r, counts=counts,
                                         allocated_ns=int((90 if arm in ("rust", "golem") and r == 5 else 60)*1e9),
                                         elapsed_ns=50_000_000_000, cleanup_ns=0) for r in range(1, 6)]
                if arm in ("existing", "diversity"):
                    old = arm == "existing"
                    partial = old and trial == 1
                    run["confirmation"] = dict(counts, shortlisted=4, successful=3 if partial else 4,
                                               late=0, failed=int(partial), incomplete=0, fallback=False,
                                               reason="driver_exit", shortlist_graphs=["start", "old", arm, "fourth"],
                                               cv_disagreements=[.25, .75] if old else [.5, 1.],
                                               reserve_disagreements=[0., .5] if old else [.5, 1.],
                                               distinct_predictions=2 if old else 4, shortlist_ns=1_000_000_000,
                                               elapsed_ns=10_000_000_000, allocated_ns=29_000_000_000)
                elif arm != "provisional":
                    run["checkpoints"] = {"300": counts}
                    if trial == 1 and arm == "golem":
                        run["valid_timing"] = False
        selection = {"suite_profile": "diversity_shortlisting", "datasets": {"fixture": {
            "starter": {"graph_id": "start"}, "runs": runs,
        }}}
        with patch.object(np, "quantile", wraps=np.quantile) as quantile:
            report = finalist.report(selection, "a"*64, {"fixture": split},
                                     {"fixture": scores}, {"fixture": predictions})
        self.assertIn("| Diversity vs existing shortlist | 10 / 0 / 0 / 0 |", report)
        self.assertIn("| Diversity vs GOLEM | 9 / 0 / 0 / 1 |", report)
        self.assertIn("| 9 | +2.000000 / +2.000000 | +0.500000 / +0.500000 | +0.500000 / +0.500000 |", report)
        self.assertIn("| Physical | 9600.000000 | 600.000000 | 7500.000000 | 220.000000 | 120 | 79 |", report)
        self.assertIn("| Policy totals | 12600.000000 | 600.000000 | 10000.000000 | 220.000000 | 160 | 79 |", report)
        self.assertIn("| Rust with diversity-aware shortlist | 0 / 10 | 0 / 10 | 4.000000 / 4.000000 |", report)
        self.assertIn("| Rust with diversity-aware shortlist | 10 | 1 |", report)
        self.assertEqual(quantile.call_count, 3)
        for query in quantile.call_args_list:
            self.assertEqual(len(query.args[0]), 10000)
            self.assertEqual(query.args[1], (0.05/16, 1-0.05/16))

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
