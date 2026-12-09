import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from branching_benchmark import compare, gain_kind, paired_intervals, score, winner_of, write_record
from frozen_data import digest


class BenchmarkTests(unittest.TestCase):
    def test_exact_fitness_ties_use_submission_order(self):
        rows = [{"id": 0, "fitness": -0.5}, {"id": 1, "error": {}},
                {"id": 2, "fitness": -0.500000001}, {"id": 3, "fitness": -0.500000001}]
        self.assertEqual(winner_of(rows)["id"], 2)
        self.assertEqual(gain_kind(1e-9), "tie")
        self.assertEqual(gain_kind(-0.02), "loss")
        self.assertEqual(gain_kind(0.02), "win")
        self.assertEqual(gain_kind(None), "unavailable")

    def test_scoring_rejects_changed_receipts_and_runs_before_input_access(self):
        with tempfile.TemporaryDirectory() as temporary, patch("branching_benchmark.SEEDS", range(1, 2)):
            path = Path(temporary)
            runs = path / "runs"
            runs.mkdir()
            args = SimpleNamespace(selection=path / "selection.json", receipt=path / "selection.sha256", runs=runs)
            for name in ("golem-1.json", "rust-1.json"):
                write_record(runs / name, {"winner": None})
            write_record(args.selection, {"version": 1, "runs": {
                name: {"sha256": digest(runs / name)} for name in ("golem-1.json", "rust-1.json")
            }})
            args.receipt.write_text("changed")
            with self.assertRaisesRegex(ValueError, "Selection fingerprint changed"):
                score(args)
            args.receipt.write_text(digest(args.selection))
            (runs / "golem-1.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "Frozen run golem-1.json changed"):
                score(args)

    def test_report_keeps_test_regression_tie_and_missing_pair(self):
        with tempfile.TemporaryDirectory() as temporary, patch("branching_benchmark.SEEDS", range(1, 4)):
            path = Path(temporary)
            runs = path / "runs"
            runs.mkdir()
            starter = {"id": 0, "graph_id": "starter", "fitness": -0.5}
            test_rows = list(range(40, 61))
            choices = {
                "rust-1": ("improved", -0.6), "golem-1": ("regressed", -0.6),
                "rust-2": ("starter", -0.5), "golem-2": ("starter", -0.5),
                "rust-3": ("improved", -0.6), "golem-3": None,
            }
            frozen = {}
            for tag, choice in choices.items():
                winner = {"id": 6, "graph_id": choice[0], "fitness": choice[1]} if choice else None
                attempted = 60 if choice else 12
                fields = ("startup_seconds", "search_seconds", "evolution_seconds", "fit_seconds",
                          "score_seconds", "exchange_seconds", "evaluation_other_seconds", "dispatcher_other_seconds")
                file = runs / f"{tag}.json"
                write_record(file, {"counts": {"attempted": attempted, "successful": attempted, "failed": 0, "reused": 0},
                                    "evolution_steps": 9, "stop_reason": "evaluation_limit" if choice else "optimizer_stopped",
                                    "manifest": {"policy": tag.split("-")[0], "dataset": "Tabular fixture",
                                                 "splits": {"train": list(range(30)),
                                                            "validation": list(range(30, 40)), "test": test_rows},
                                                 "split_seeds": {"test": 44, "validation": 45}}, "rejected_graphs": [],
                                    "timings": dict.fromkeys(fields, 1.0), "evaluations": [
                                        {"id": index, "fitness": -0.5, "graph_id": "starter",
                                         "elapsed_search_seconds": index + 1} for index in range(attempted)
                                    ]})
                frozen[file.name] = {"winner": winner, "sha256": digest(file)}
            selection, receipt = path / "selection.json", path / "selection.sha256"
            write_record(selection, {"version": 1, "runs": frozen, "starter": starter, "frozen_at_unix_ns": 10,
                                     "starter_fitness": {"starter": -0.5}, "split_sha256": "fixture"})
            selection_hash = digest(selection)
            receipt.write_text(selection_hash)
            test_results = path / "test-results.json"
            targets = [row % 2 for row in test_rows]
            predictions = path / "test-predictions.json"
            prediction_graphs = {"starter": [0] * len(targets), "improved": targets,
                                 "regressed": [1 - target for target in targets]}
            write_record(predictions, {"selection_sha256": selection_hash, "row_ids": test_rows, "graphs": prediction_graphs})
            refits = path / "test-refits.json"
            write_record(refits, {})
            order = ("frozen_at_unix_ns", "refit_started_unix_ns", "refit_finished_unix_ns",
                     "features_opened_unix_ns", "predictions_persisted_unix_ns", "labels_opened_unix_ns",
                     "scoring_finished_unix_ns")
            write_record(test_results, {"version": 1, "selection_sha256": selection_hash, "row_ids": test_rows,
                                        "targets": targets, "prediction_sha256": digest(predictions),
                                        "refit_sha256": digest(refits), "events": dict(zip(order, range(10, 17))),
                                        "graphs": {key: {"test_f1": value} for key, value in
                                                   (("starter", 0.33), ("improved", 1.0), ("regressed", 0.0))}})
            output = path / "comparison.md"
            compare(SimpleNamespace(selection=selection, receipt=receipt, runs=runs,
                                    test_results=test_results, output=output))
            report = output.read_text()
            self.assertIn("21 sealed test rows", report)
            self.assertIn("Split seeds 44 for test and 45 for validation.", report)
            self.assertIn("Eligible 60-attempt pairs **2 / 3**", report)
            self.assertIn("| rust | 2 / 1 / 0 / 0 | 2 / 1 / 0 / 0 | +0.335000 |", report)
            self.assertIn("| golem | 1 / 1 / 0 / 1 | 0 / 1 / 1 / 1 | -0.165000 |", report)

    def test_bootstrap_matches_direct_shared_row_resamples(self):
        import numpy as np
        from sklearn.metrics import f1_score

        targets = np.array([0, 0, 0, 1, 1, 1, 2, 2])
        predictions = {"starter": [0, 1, 0, 1, 2, 2, 2, 0], "other": [0, 0, 0, 1, 1, 2, 0, 2]}
        paired = [{"rust": "other", "golem": "starter"}, {"rust": "starter", "golem": "other"}]
        replicates = 30
        result = paired_intervals(targets, predictions, "starter", paired, replicates=replicates)
        rng = np.random.default_rng(104729)
        draws = np.hstack([rng.choice(rows, size=(replicates, len(rows)), replace=True)
                           for rows in (np.flatnonzero(targets == label) for label in range(3))])
        differences = []
        for rows in draws:
            baseline, other = (f1_score(targets[rows], np.asarray(predictions[key])[rows], average="weighted")
                               for key in ("starter", "other"))
            differences.append((other - baseline) / 2)
        expected = np.percentile(differences, [2.5, 97.5])
        np.testing.assert_allclose(result["rust"], expected)
        np.testing.assert_allclose(result["golem"], expected)


if __name__ == "__main__":
    unittest.main()
