import argparse
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cv_data import row_hash
from evaluator import Evaluator
from test_dag_evaluator import CASES, FAULTS, direct_operations, synthetic_fixture


def verify_live(args):
    with tempfile.TemporaryDirectory(prefix="fedot-cv-parity-") as directory:
        evaluator = Evaluator(args.fedot_root, args.golem_root, Path(directory),
                              args.development / "split.json", branching=True,
                              cv_path=args.development / "folds.json")
        verify_dags(evaluator, json.loads(args.report.read_bytes()), args.development.parent.parent)


def verify_dags(evaluator, report, suite):
    from baseline import run_search
    from graph_catalogue import parse_catalogue
    from sklearn.metrics import f1_score
    from cv_data import CATALOGUE_SHA256

    records = report["evaluations"]
    assert report["manifest"]["folds_sha256"] == evaluator.manifest["folds_sha256"]
    assert report["manifest"]["frozen_split_sha256"] == evaluator.manifest["frozen_split_sha256"]
    assert len(records) == 2 * len(CASES) + len(FAULTS)
    for i, graph in enumerate(CASES.values()):
        oof = {}
        for fold, rows in enumerate(evaluator.cv):
            score, labels, matrices = direct_operations(evaluator, graph, rows)
            expected = [item["label"] for item in labels]
            oof.update((item["row_id"], item["label"]) for item in labels)
            for record in records[2 * i:2 * i + 2]:
                slot = record["folds"][fold]
                assert slot["status"] == "scored" and slot["root_fit_invoked"] is True
                assert slot["node_fits"] == slot["node_predictions"] == len(graph["nodes"])
                assert slot["labels"] == expected and slot["root_matrices"] == matrices
                assert abs(slot["fitness"] - score) <= 1e-8
        dev = evaluator.splits["development"]
        assert sorted(oof) == dev
        expected = f1_score(evaluator.targets[dev], [oof[row] for row in dev], average="weighted")
        for record in records[2 * i:2 * i + 2]:
            assert abs(record["fitness"] + expected) <= 1e-8
    for record, fault in zip(records[2 * len(CASES):], FAULTS, strict=True):
        assert "fitness" not in record and record["charged_slots"] == 5
        assert record["folds"][0]["status"] == "failed"
        assert record["folds"][0]["error"]["stage"] == ("score" if fault == "score_targets" else "fit")
        assert all(slot["status"] == "skipped" and not slot["root_fit_invoked"] for slot in record["folds"][1:])

    catalogue = parse_catalogue((suite / "graph-catalogue.json").read_bytes())
    native = run_search(evaluator, 1, max_attempts=6, catalogue=catalogue, catalogue_sha256=CATALOGUE_SHA256)
    assert native["counts"]["charged_slots"] == native["counts"]["root_fit_invocations"] == 30, native["counts"]
    assert native["counts"]["successful"] == 6 and len(report["starters"]) == 6
    for rust, golem in zip(report["starters"], native["evaluations"], strict=True):
        assert abs(rust["fitness"] - golem["fitness"]) <= 1e-8
        for left, right in zip(rust["folds"], golem["folds"], strict=True):
            assert left["labels"] == right["labels"]
    best_rust = min(report["starters"], key=lambda record: (record["fitness"], record["id"]))
    assert native["winner"]["id"] == best_rust["id"]
    print(f"Live CV parity passed for {evaluator.manifest['dataset_id']}: "
          f"five folds, direct FEDOT labels and F1, shuffled branches, failed folds, and both drivers' six starters.")


class CvEvaluatorTests(unittest.TestCase):
    def test_pooled_zero_and_failed_fold(self):
        evaluator = self.evaluator
        graph = CASES["shared_ancestor"]
        with patch.object(evaluator, "measure", return_value=0.0):
            zero = evaluator.evaluate(0, graph)
        self.assertEqual(zero["fitness"], 0.0)
        self.assertEqual(zero["charged_slots"], 5)
        self.assertTrue(all(slot["root_fit_invoked"] for slot in zero["folds"]))
        failed = evaluator.evaluate(1, graph, row_fault="duplicate")
        self.assertNotIn("fitness", failed)
        self.assertEqual([slot["status"] for slot in failed["folds"]], ["failed"] + ["skipped"] * 4)
        self.assertFalse(any(slot["root_fit_invoked"] for slot in failed["folds"]))
        with patch.object(evaluator, "measure", return_value=float("nan")):
            invalid = evaluator.evaluate(2, graph)
        self.assertTrue(all(not self.evaluator.np.isfinite(slot.get("fitness", self.evaluator.np.nan))
                            for slot in invalid["folds"]))
        self.assertNotIn("fitness", invalid)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fedot-root", type=Path, required=True)
    parser.add_argument("--golem-root", type=Path, required=True)
    parser.add_argument("--development", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.report:
        verify_live(args)
    else:
        with tempfile.TemporaryDirectory(prefix="fedot-cv-test-") as directory:
            root = Path(directory)
            evaluator = Evaluator(args.fedot_root, args.golem_root, root / "cache",
                                  synthetic_fixture(root), branching=True)
            dev = list(range(147))
            evaluator.splits["development"] = dev
            evaluator.cv = [(sorted(set(dev) - set(dev[k::5])), dev[k::5]) for k in range(5)]
            evaluator.manifest["cv_folds"] = [
                {"fold": k, "fit_rows_sha256": row_hash(train), "score_rows_sha256": row_hash(val), "score_rows": val}
                for k, (train, val) in enumerate(evaluator.cv)
            ]
            CvEvaluatorTests.evaluator = evaluator
            unittest.main(argv=[sys.argv[0]])
