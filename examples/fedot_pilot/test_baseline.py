import argparse
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from baseline import run_search
from evaluator import GOLEM_REVISION, initial_graphs, verify_checkout, verify_import


class StubEvaluator:
    manifest = {}

    def __init__(self, fail_ids=()):
        self.fail_ids = fail_ids
        self.calls = []

    def evaluate(self, attempt_id, graph, *, refit=False):
        self.calls.append((attempt_id, refit))
        if attempt_id in self.fail_ids:
            return {"id": attempt_id, "error": {"stage": "fit", "message": "forced failure"}}
        return {"id": attempt_id, "test_f1" if refit else "fitness": 0.0}


class BaselineTests(unittest.TestCase):
    def test_native_search_respects_both_production_limits(self):
        evaluator = StubEvaluator()
        report = run_search(evaluator, seed=1)
        self.assertEqual([row["graph"] for row in report["evaluations"][:2]], initial_graphs())
        self.assertEqual([len(batch["ids"]) for batch in report["batches"]], [2] * 6)
        self.assertEqual(report["counts"], {"attempted": 12, "successful": 12, "failed": 0, "reused": 0})
        self.assertEqual(report["evolution_steps"], 5)
        self.assertEqual(report["stop_reason"], "evaluation_limit")
        self.assertEqual(report["winner"]["id"], 0)
        self.assertEqual(evaluator.calls, [(i, False) for i in range(12)] + [(0, True)])

    def test_step_limit_can_stop_before_attempt_limit(self):
        report = run_search(StubEvaluator(), seed=1, max_steps=1)
        self.assertEqual(report["evolution_steps"], 1)
        self.assertEqual(report["counts"]["attempted"], 4)
        self.assertEqual(report["stop_reason"], "generation_limit")

    def test_cap_allows_only_the_final_partial_batch(self):
        evaluator = StubEvaluator()
        report = run_search(evaluator, seed=1, max_attempts=3)
        self.assertEqual([batch["ids"] for batch in report["batches"]], [[0, 1], [2]])
        self.assertEqual(report["stop_reason"], "evaluation_limit")
        self.assertEqual(evaluator.calls, [(0, False), (1, False), (2, False), (0, True)])

    def test_duplicate_and_replayed_failed_uid_consume_one_attempt(self):
        from golem.core.optimisers.genetic.gp_optimizer import EvoGraphOptimizer

        native_initial = EvoGraphOptimizer._initial_population

        def replay(optimizer, dispatch):
            native_initial(optimizer, lambda individuals: dispatch([individuals[0], *individuals]))
            self.assertEqual(dispatch(optimizer.initial_individuals), optimizer.initial_individuals[1:])

        evaluator = StubEvaluator(fail_ids=(0,))
        with patch.object(EvoGraphOptimizer, "_initial_population", replay):
            report = run_search(evaluator, seed=1, max_steps=0)
        self.assertEqual(evaluator.calls, [(0, False), (1, False), (1, True)])
        self.assertEqual(report["counts"], {"attempted": 2, "successful": 1, "failed": 1, "reused": 1})
        self.assertEqual(report["evaluations"][0]["error"]["stage"], "fit")
        self.assertEqual(report["winner"]["fitness"], 0.0)

    def test_no_winner_on_empty_or_all_failed_search(self):
        for max_attempts, expected_attempts, stop in ((0, 0, "evaluation_limit"), (12, 2, "no_scored_parents")):
            with self.subTest(max_attempts=max_attempts):
                evaluator = StubEvaluator(fail_ids=(0, 1))
                report = run_search(evaluator, seed=1, max_attempts=max_attempts)
                self.assertEqual(report["counts"]["failed"], expected_attempts)
                self.assertEqual(evaluator.calls, [(i, False) for i in range(expected_attempts)])
                self.assertEqual(report["evolution_steps"], 0)
                self.assertEqual(report["stop_reason"], stop)
                self.assertIsNone(report["winner"])
                self.assertIsNone(report["refit"])

    def test_unexpected_evaluator_error_accounts_for_pending_ids(self):
        evaluator = StubEvaluator()
        with patch.object(evaluator, "evaluate", side_effect=RuntimeError("evaluation interrupted")) as evaluate:
            report = run_search(evaluator, seed=1)
        evaluate.assert_called_once()
        self.assertEqual(report["stop_reason"], "evaluator_interrupted")
        self.assertIn("evaluation interrupted", report["interruption"])
        self.assertEqual(report["counts"]["failed"], 2)
        self.assertEqual([row["id"] for row in report["evaluations"]], [0, 1])
        self.assertIsNone(report["refit"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--golem-root", type=Path, required=True)
    args = parser.parse_args()
    verify_checkout(args.golem_root, GOLEM_REVISION)
    sys.path.insert(0, str(args.golem_root.resolve()))
    verify_import("golem", args.golem_root)
    unittest.main(argv=[sys.argv[0]])
