import copy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from cv_data import CROSS_RESTART_DATASETS, CROSS_RESTART_MODE
from finalist_benchmark import Suite, confirmation_keys, score_or_compare, search_plan
from finalist_confirmation import verify_confirmation_shortlist
from frozen_data import digest
from timed import replay, write_json

GRAPH = "a"
SOURCE = {"restart": 1, "id": 5, "payload_sha256": "b" * 64}


def history():
    prior = {
        "graph_id": GRAPH, "fitness": -0.75, "payload_sha256": SOURCE["payload_sha256"],
        "folds": [
            {"fold": i, "status": "scored", "labels": [0, 1], "fitness": -0.75,
             "fit_rows_sha256": str(i), "score_rows_sha256": str(i + 1)}
            for i in range(5)
        ],
    }
    cached = {"id": 0, "fitness": prior["fitness"], "cache_source": SOURCE, "charged_slots": 0, "folds": [
        slot | {"fit_completed": False, "fit_started": False, "root_fit_invoked": False,
                "fit_seconds": 0, "score_seconds": 0, "evaluation_other_seconds": 0,
                "node_fits": 0, "node_predictions": 0}
        for slot in prior["folds"]
    ]}
    events = [
        {"kind": "ready", "at_ns": 10, "manifest": {}},
        {"kind": "admit", "at_ns": 20, "id": 0, "graph_id": GRAPH, "parent_id": None, "edit": None, "generation": 0},
        {"kind": "payload", "at_ns": 30, "id": 0, "result": cached},
        {"kind": "outcome", "at_ns": 40, "id": 0, "payload_seq": 2, "worker_seconds": 0},
    ]
    return events, {(1, 5): prior}


def replay_hit(events, sources, worker=()):
    catalogue = {"graphs": {GRAPH: {"nodes": []}}, "starters": [GRAPH]}
    return replay(events, worker, catalogue, "rust", 0, 50, cache_sources=sources)


class CrossRestartTests(unittest.TestCase):
    def test_schedule_has_matched_budget_and_alternates_arms(self):
        plan = search_plan(1, datasets=CROSS_RESTART_DATASETS)
        keys = confirmation_keys(1, CROSS_RESTART_DATASETS)
        a, b = CROSS_RESTART_DATASETS
        self.assertEqual(keys, [(a, 1, "rust"), (a, 1, "cached"), (b, 1, "cached"), (b, 1, "rust")])
        self.assertEqual(len(plan), 20)
        for i, key in enumerate(keys):
            block = plan[i * 5:(i + 1) * 5]
            self.assertTrue(all((w["dataset"], w["trial"], w["arm"]) == key and w["driver"] == "rust" for w in block))
            self.assertEqual([w["seed"] for w in block], [1, 2, 3, 4, 5])
            self.assertEqual(sum(w["time_budget_ns"] for w in block) + 30_000_000_000, 330_000_000_000)

    def test_hit_has_zero_physical_work(self):
        events, sources = history()
        counts = replay_hit(events, sources)["counts"]
        self.assertEqual((counts["successful"], counts["cache_hits"], counts["fresh_successful"]), (1, 1, 0))
        self.assertEqual((counts["root_fit_invocations"], counts["node_fits"]), (0, 0))

    def test_late_hit_stays_incomplete(self):
        events, sources = history()
        events[-1]["at_ns"] = 51
        counts = replay_hit(events, sources)["counts"]
        self.assertEqual((counts["cache_hits"], counts["late"], counts["incomplete"]), (0, 1, 1))

    def test_replay_rejects_modified_source_or_worker_dispatch(self):
        events, sources = history()
        tampered = copy.deepcopy(events)
        tampered[2]["result"]["folds"][0]["labels"] = [1, 0]
        with self.assertRaisesRegex(ValueError, "differs from the earlier fresh evaluation"):
            replay_hit(tampered, sources)
        with self.assertRaisesRegex(ValueError, "differs from the earlier fresh evaluation"):
            replay_hit(events, {})
        with self.assertRaisesRegex(ValueError, "dispatched physical work"):
            replay_hit(events, sources, [{"id": 0, "fold": 1, "kind": "fold_start", "at_ns": 21}])

    def test_scoring_stops_before_resolving_a_holdout(self):
        suite = object.__new__(Suite)
        suite.datasets = CROSS_RESTART_DATASETS
        with patch("finalist_benchmark.verify_receipt") as receipt:
            with self.assertRaisesRegex(ValueError, "keeps holdouts sealed"):
                score_or_compare(SimpleNamespace(command="score"), suite)
            receipt.assert_not_called()

    def test_confirmation_requires_all_four_frozen_shortlists(self):
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            reserve = root / "reserve"
            suite = root / "suite"
            dataset = CROSS_RESTART_DATASETS[0]
            identity = {"dataset": dataset, "trial": 1, "arm": "cached"}
            files, seals = {}, {}
            for name, trial, arm in confirmation_keys(1, CROSS_RESTART_DATASETS):
                key = f"{name}/{trial}/{arm}"
                path = suite / name / "shortlists" / "01" / arm / "shortlist.json"
                path.parent.mkdir(parents=True)
                write_json(path, {"identity": {"dataset": name, "trial": trial, "arm": arm}, "candidates": []})
                files[key], seals[key] = path, digest(path)
            key = f"{dataset}/1/cached"
            manifest = {"dataset_id": dataset, "suite_profile": CROSS_RESTART_MODE,
                        "reserve_root": str(reserve), "policy_sha256": "a" * 64}
            inputs = {"identity": identity, "candidates": [], "reserve_root": str(reserve),
                      "phase": {"path": str(suite / "shortlists.json")},
                      "shortlist": {"path": str(files[key]), "sha256": seals[key]}}
            phase = {"policy_sha256": manifest["policy_sha256"], "shortlists": seals}
            verify_confirmation_shortlist(inputs, phase, manifest)
            sibling = f"{CROSS_RESTART_DATASETS[1]}/1/rust"
            files[sibling].write_text('{"changed": true}\n')
            with self.assertRaisesRegex(ValueError, "Changed benchmark record"):
                verify_confirmation_shortlist(inputs, phase, manifest)


if __name__ == "__main__":
    unittest.main()
