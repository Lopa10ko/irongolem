import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from finalist_benchmark import Suite, search_plan, search_summary, verify_receipt, write_receipt
from cv_data import FINALIST_POLICY
from frozen_data import digest
from timed import _window_inputs, write_json


class ScheduleTests(unittest.TestCase):
    def test_window_inputs_derive_the_frozen_split_fingerprint(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            window = search_plan(1)[0]
            split = path / window["dataset"] / "development" / "split.json"
            split.parent.mkdir(parents=True)
            policy = FINALIST_POLICY | {"rust_binary_sha256": "a"*64}
            write_json(path / "policy.json", policy)
            write_json(split, {"profile": "branching_cv", "suite_profile": "finalist_confirmation",
                               "dataset_id": window["dataset"], "scikit_learn": "1.6.1",
                               "folds_sha256": "b"*64, "policy_sha256": digest(path / "policy.json")})
            ready = _window_inputs(path, policy, window, "host")
            self.assertEqual(ready["manifest"]["frozen_split_sha256"], digest(split))

    def test_all_windows_are_paired_and_budgets_match(self):
        schedule = search_plan()
        self.assertEqual(len(schedule), 300)
        self.assertEqual(len(search_plan(1)), 30)
        self.assertEqual(len({tuple(x.items()) for x in schedule}), 300)
        for trial in range(1, 11):
            for cohort in ("uci-cmc", "uci-deterding-vowel"):
                actual = [x for x in schedule if (x["trial"], x["dataset"]) == (trial, cohort)]
                budgets = Counter()
                for event in actual:
                    budgets[event["arm"]] += event["time_budget_ns"]
                    self.assertEqual(event["seed"], 5*(trial-1)+event["restart"])
                self.assertEqual(budgets, {"confirmation": 300_000_000_000,
                                          "rust": 330_000_000_000, "golem": 330_000_000_000})

    def test_trial_union_and_continuous_control_checkpoint(self):
        with TemporaryDirectory() as folder:
            suite = object.__new__(Suite)
            suite.path = Path(folder).resolve()
            history = []
            windows = [window for window in search_plan(1) if window["dataset"] == "uci-cmc" and window["arm"] == "rust"]
            for window in windows:
                path = suite.run_path(window)
                path.parent.mkdir(parents=True, exist_ok=True)
                first = {"id": 0, "graph_id": "same", "fitness": -.5, "completed_ns": 10,
                         "folds": [{"labels": [0, 1]}]}
                late = {"id": 1, "graph_id": "new", "fitness": -.9, "completed_ns": 65_000_000_000,
                        "folds": [{"labels": [1, 0]}]}
                rows = [first, late] if window["restart"] == 5 else [first]
                counts = {"attempted": len(rows), "successful": len(rows), "distinct_graphs": len(rows)}
                timing = {"origin_ns": 1, "elapsed_ns": 60, "startup_ns": 1, "cleanup_ns": 1,
                          "valid": True, "checkpoints": {"60": {"completed": 1}}}
                write_json(path, {"evaluations": rows, "counts": counts, "timed": timing, "stop_reason": "deadline"})
                journal = path.parent.parent / "journals" / path.stem
                journal.mkdir(parents=True)
                (journal/"driver.jsonl").write_text('{"kind":"admit","at_ns":2,"seq":0}\n')
                history.append({"window": window, "run_sha256": digest(path), "winner": rows[-1], "valid": True})
            summary = search_summary(suite, history)
            self.assertEqual(summary["counts"], {"attempted": 6, "successful": 6, "distinct_graphs": 2,
                                                 "distinct_predictions": 2})
            self.assertEqual(summary["winner"]["graph_id"], "new")
            self.assertEqual(summary["checkpoints"]["300"], {"attempted": 5, "successful": 5,
                                                              "distinct_graphs": 1, "distinct_predictions": 1,
                                                              "best_f1": .5})

    def test_receipt_and_sibling_artifact_changes_are_rejected(self):
        with TemporaryDirectory() as folder:
            suite = object.__new__(Suite)
            suite.path = Path(folder).resolve()
            receipt = suite.path / "shortlists.json"
            write_receipt(receipt, {"receipt": "original"})
            self.assertEqual(verify_receipt(receipt)[0], {"receipt": "original"})
            other = suite.path / "deterding-record.json"
            write_json(other, {"inputs": "original"})
            files = {other.name: digest(other)}
            suite.verify_files(files)
            other.write_text('{}')
            with self.assertRaisesRegex(ValueError, "artifact changed"):
                suite.verify_files(files)
            receipt.write_text('{}')
            with self.assertRaisesRegex(ValueError, "Changed receipt"):
                verify_receipt(receipt)


if __name__ == "__main__":
    unittest.main()
