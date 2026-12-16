import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from finalist_benchmark import (
    Suite, confirmation_keys, score_or_compare, search_plan, search_summary, selection_document, str_key,
    verify_receipt, write_receipt,
)
from cv_data import BLOCKED_PROMOTIONS_DATASETS, DIVERSITY_DATASETS, FINALIST_POLICY, QUALITY_GATE_DATASETS
from frozen_data import digest
from timed import _window_inputs, read_json, write_json


class ScheduleTests(unittest.TestCase):
    def test_blocked_promotions_scoring_stops_before_touching_holdouts(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            for name in ("test-refits", "test-predictions", "test-results"):
                write_json(path / f"{name}.json", {"planted": True})
            suite = object.__new__(Suite)
            suite.path, suite.datasets = path, BLOCKED_PROMOTIONS_DATASETS
            with patch("finalist_benchmark.verify_receipt") as receipt, \
                    patch("finalist_score.score") as score:
                with self.assertRaisesRegex(ValueError, "keeps holdouts sealed"):
                    score_or_compare(SimpleNamespace(command="score"), suite)
                receipt.assert_not_called()
                score.assert_not_called()

    def test_quality_gate_schedules_only_one_physical_block_and_confirmation(self):
        for datasets in (QUALITY_GATE_DATASETS, BLOCKED_PROMOTIONS_DATASETS):
            with self.subTest(datasets=datasets):
                self.check_shared_schedule(datasets)

    def check_shared_schedule(self, datasets):
        schedule = search_plan(datasets=datasets)
        self.assertEqual(len(schedule), 100)
        self.assertEqual(len(search_plan(1, datasets=datasets)), 10)
        self.assertEqual(len({tuple(w.items()) for w in schedule}), len(schedule))
        keys = confirmation_keys(10, datasets)
        self.assertEqual(len(keys), 20)
        for i, key in enumerate(keys):
            dataset, trial, arm = key
            self.assertIsNone(arm)
            self.assertEqual(str_key(*key), f"{dataset}/{trial}")
            for restart, window in enumerate(schedule[5*i:5*i+5], 1):
                self.assertEqual(window, {"dataset": dataset, "trial": trial, "restart": restart, "arm": "shared",
                                          "seed": 5*(trial-1)+restart, "driver": "rust", "time_budget_ns": 60_000_000_000})

    def test_quality_gate_binds_both_decisions_and_rejects_an_edited_sibling(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            starter = {"id": 0, "graph_id": "starter", "fitness": -.8}
            challenger = {"id": 1, "graph_id": "challenger", "fitness": -.9}
            keys = confirmation_keys(10, QUALITY_GATE_DATASETS)
            windows = [{"window": window} for window in search_plan(datasets=QUALITY_GATE_DATASETS)]
            shortlists, trials = {}, []
            suite = object.__new__(Suite)
            suite.path, suite.datasets = path, QUALITY_GATE_DATASETS
            suite.quality_gate, suite.diversity = True, False
            suite.policy_sha = "policy"
            suite.pin = {"cv_margin": "0.010", "confirmation_budget_ns": 30_000_000_000}
            suite.splits = {dataset: SimpleNamespace(manifest={"dataset_id": dataset}) for dataset in suite.datasets}
            suite.starters = {dataset: {"winner": starter} for dataset in suite.datasets}
            suite.runtimes = {dataset: {} for dataset in suite.datasets}
            for dataset, trial, _ in keys:
                short = shortlists[str_key(dataset, trial)] = {"identity": {"shared_sha256": str_key(dataset, trial)},
                    "candidates": [starter, challenger | {"fitness": -.78}]}
                ledger = suite.trial_path("confirmations", dataset, trial) / "confirmation.json"
                ledger.parent.mkdir(parents=True)
                write_json(ledger, {"winner": challenger, "valid_timing": True,
                                    "counts": {"fallback": False},
                                    "outcomes": [starter, challenger]})
                trials.append({"dataset": dataset, "trial": trial, "winner": challenger, "valid_timing": True,
                               "counts": {}, "metrics": {}, "reason": "exited", "shortlist_ns": 1,
                               "allocated_ns": 29_999_999_999, "elapsed_ns": 3,
                               "files": {str(ledger.relative_to(path)): digest(ledger)},
                               "shared_sha256": short["identity"]["shared_sha256"]})
            suite.verify_shortlists = lambda: ({"frozen_at_unix_ns": 0}, "shortlists", {"windows": windows}, shortlists)
            with patch("finalist_benchmark.search_summary", return_value={"winner": challenger, "valid_timing": True}), \
                    patch("finalist_benchmark.verify_confirmation_audit", return_value=({"trials": trials}, "audit")):
                frozen = selection_document(suite, 1)
                self.assertEqual(frozen["cv_margin"], "0.010")
                for dataset in suite.datasets:
                    runs = frozen["datasets"][dataset]["runs"]
                    self.assertEqual(len(runs), 20)
                    for trial in range(1, 11):
                        reserve, gated = runs[f"reserve-only-{trial}.json"], runs[f"cv-gated-{trial}.json"]
                        self.assertEqual(reserve["confirmation_sha256"], gated["confirmation_sha256"])
                        self.assertEqual(reserve["winner"], challenger)
                        self.assertEqual(gated["winner"], starter)
                frozen["datasets"][suite.datasets[1]]["runs"].pop("cv-gated-10.json")
                write_receipt(path / "selection.json", frozen)
                with patch("finalist_score.score") as score:
                    with self.assertRaisesRegex(ValueError, "Final choice disagrees"):
                        score_or_compare(SimpleNamespace(command="score"), suite)
                    score.assert_not_called()

    def test_diversity_measures_one_shared_search_and_two_confirmation_keys(self):
        schedule = search_plan(datasets=DIVERSITY_DATASETS)
        self.assertEqual(len(schedule), 300)
        self.assertEqual(len(search_plan(1, datasets=DIVERSITY_DATASETS)), 30)
        self.assertEqual(len({tuple(w.items()) for w in schedule}), len(schedule))
        keys = confirmation_keys(10, DIVERSITY_DATASETS)
        self.assertEqual(len(keys), 40)
        self.assertEqual(len({str_key(*key) for key in keys}), len(keys))
        for dataset_index, dataset in enumerate(DIVERSITY_DATASETS):
            for trial in range(1, 11):
                windows = [w for w in schedule if w["dataset"] == dataset and w["trial"] == trial]
                self.assertEqual(len(windows), 15)
                self.assertEqual({w["seed"] for w in windows}, set(range(5*(trial-1)+1, 5*trial+1)))
                expected = ("shared", "rust", "golem")
                rotation = (trial-1+dataset_index) % 3
                self.assertEqual(tuple(w["arm"] for w in windows[::5]), expected[rotation:] + expected[:rotation])
                self.assertEqual([w["time_budget_ns"] for w in windows if w["arm"] == "shared"], [60_000_000_000]*5)
                self.assertEqual(sum(w["time_budget_ns"] for w in windows if w["arm"] == "rust"), 330_000_000_000)
                self.assertEqual(sum(w["time_budget_ns"] for w in windows if w["arm"] == "golem"), 330_000_000_000)
                arms = [arm for name, t, arm in keys if (name, t) == (dataset, trial)]
                order = ["existing", "diversity"] if (trial-1+dataset_index) % 2 == 0 else ["diversity", "existing"]
                self.assertEqual(arms, order)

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

    def test_diversity_requires_each_sibling_shortlist_with_its_own_arm_identity(self):
        self.check_shortlist_identity(DIVERSITY_DATASETS, 40)

    def test_quality_gate_rejects_a_shortlist_from_another_trial(self):
        self.check_shortlist_identity(QUALITY_GATE_DATASETS, 20)

    def check_shortlist_identity(self, datasets, count):
        with TemporaryDirectory() as folder:
            suite = object.__new__(Suite)
            suite.path = Path(folder)
            suite.datasets = datasets
            suite.policy_sha = "policy"
            suite.pin = {"confirmation_budget_ns": 30_000_000_000}
            suite.starters = {}
            suite.verify_search_audit = lambda through: {"windows": [{"finished_ns": 0}]}
            suite.audit_path("search", 10).parent.mkdir()
            write_json(suite.audit_path("search", 10), {"complete": True})
            inputs, paths = {}, {}
            suite.search_inputs = lambda dataset, trial, entries, arm: inputs[dataset, trial, arm]
            for index, key in enumerate(confirmation_keys(10, suite.datasets)):
                dataset, trial, arm = key
                identity = {"dataset": dataset, "trial": trial, "arm": arm or "shared",
                            "shared_sha256": f"{dataset}/{trial}"}
                inputs[key] = {"arm": arm, "identity": identity}
                directory = suite.trial_path("shortlists", *key)
                directory.mkdir(parents=True)
                write_json(directory / "inputs.json", inputs[key])
                path = directory / "shortlist.json"
                write_json(path, {"identity": identity, "charged_ns": 1, "remaining_ns": 29_999_999_999,
                                  "timing": {"origin_ns": index*2, "finished_ns": index*2+1}, "journal": {"files": {}}})
                paths[str_key(*key)] = digest(path)
            receipt = suite.path / "shortlists.json"
            record = {"policy_sha256": "policy", "starters": suite.starters, "shortlists": paths,
                      "search_audit_sha256": digest(suite.audit_path("search", 10))}
            write_receipt(receipt, record)
            self.assertEqual(len(suite.verify_shortlists()[3]), count)

            second = suite.datasets[1]
            key = (second, 1, "diversity" if datasets == DIVERSITY_DATASETS else None)
            short = suite.trial_path("shortlists", *key) / "shortlist.json"
            changed = read_json(short)
            if datasets == DIVERSITY_DATASETS:
                changed["identity"]["arm"] = "existing"
            else:
                changed["identity"]["trial"] = 2
                changed["identity"]["shared_sha256"] = inputs[second, 2, None]["identity"]["shared_sha256"]
            short.unlink()
            write_json(short, changed)
            next_receipt = receipt.with_suffix(".sha256")
            receipt.unlink()
            next_receipt.unlink()
            paths[str_key(*key)] = digest(short)
            write_receipt(receipt, record)
            with self.assertRaisesRegex(ValueError, "Frozen shortlist inputs changed"):
                suite.verify_shortlists()


if __name__ == "__main__":
    unittest.main()
