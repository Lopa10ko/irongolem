import argparse
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from baseline import main, run_search
from evaluator import GOLEM_REVISION, initial_graphs, verify_checkout, verify_import
from graph_catalogue import build_catalogue, canonical_id, compact_json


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


class BranchingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalogue = build_catalogue()

    def test_native_cv_charges_whole_individuals(self):
        class CvEvaluator(StubEvaluator):
            def evaluate(self, attempt_id, graph, *, refit=False):
                result = super().evaluate(attempt_id, graph, refit=refit)
                result.update(charged_slots=5, folds=[
                    {"fold": k, "status": "scored", "root_fit_invoked": True} for k in range(5)
                ])
                return result

        for budget, invoked in ((300, 300), (299, 295)):
            with self.subTest(budget=budget):
                evaluator = CvEvaluator()
                evaluator.manifest = {"fit_budget": budget, "cv_folds": [{"fold": k} for k in range(5)]}
                report = run_search(evaluator, seed=1, catalogue=self.catalogue)
                self.assertEqual(report["counts"]["charged_slots"], invoked)
                self.assertEqual(report["counts"]["root_fit_invocations"], invoked)
                self.assertEqual(report["counts"]["unknown_root_fits"], 0)
                self.assertEqual(report["evolution_steps"], 9)

    def test_native_branching_budget_and_lineage(self):
        evaluator = StubEvaluator()
        report = run_search(evaluator, seed=1, catalogue=self.catalogue)
        records = report["evaluations"]
        self.assertEqual(report["counts"], {"attempted": 60, "successful": 60, "failed": 0, "reused": 0})
        self.assertEqual(report["evolution_steps"], 9)
        self.assertEqual(report["stop_reason"], "evaluation_limit")
        self.assertEqual([len(batch["ids"]) for batch in report["batches"]], [6] * 10)
        self.assertEqual([len(generation) for generation in report["generations"]], [6] * 10)
        self.assertEqual([row["id"] for row in records], list(range(60)))
        self.assertEqual(evaluator.calls, [(i, False) for i in range(60)])
        self.assertIsNone(report["refit"])
        self.assertEqual(report["winner"]["id"], 0)
        self.assertEqual(report["winner"]["graph_id"], self.catalogue["starters"][0])
        self.assertEqual([record["graph_id"] for record in records[:6]], self.catalogue["starters"])
        for starter in records[:6]:
            self.assertEqual(starter["parent_ids"], [])
            self.assertIsNone(starter["edit"])
        for row in records[6:]:
            parent_id, = row["parent_ids"]
            self.assertLess(parent_id, row["id"])
            parent = records[parent_id]["graph_id"]
            self.assertEqual(canonical_id(row["graph"]), row["graph_id"])
            self.assertIn(row["graph_id"], self.catalogue["neighbors"][parent][row["edit"]])
        self.assertLess(len({row["graph_id"] for row in records}), len(records))
        qualifications = set()
        for row in records[6:]:
            if row["graph_id"] in self.catalogue["starters"]:
                continue
            graph = row["graph"]
            root_arity = sum(child == 0 for _, child in graph["edges"])
            if root_arity == 2 or len(graph["nodes"]) > 3:
                qualifications.add(root_arity)
        self.assertEqual(qualifications, {1, 2})

    def test_branching_partial_batch_and_step_limit(self):
        for limits, expected_attempts, expected_stop in (
            ({"max_attempts": 7}, 7, "evaluation_limit"),
            ({"max_steps": 1}, 12, "generation_limit"),
        ):
            with self.subTest(limits=limits):
                evaluator = StubEvaluator()
                report = run_search(evaluator, seed=1, catalogue=self.catalogue, **limits)
                self.assertEqual(report["evolution_steps"], 1)
                self.assertEqual(report["stop_reason"], expected_stop)
                self.assertEqual([batch["ids"] for batch in report["batches"]],
                                 [list(range(6)), list(range(6, expected_attempts))])
                self.assertEqual(evaluator.calls, [(i, False) for i in range(expected_attempts)])
                self.assertEqual(report["winner"]["id"], 0)

    def test_branching_interruption_charges_pending_ids_only(self):
        class InterruptedEvaluator(StubEvaluator):
            def evaluate(self, attempt_id, graph, *, refit=False):
                if attempt_id == 7:
                    self.calls.append((attempt_id, refit))
                    raise KeyboardInterrupt("forced interruption")
                return super().evaluate(attempt_id, graph, refit=refit)

        evaluator = InterruptedEvaluator()
        report = run_search(evaluator, seed=1, catalogue=self.catalogue)
        self.assertEqual(report["stop_reason"], "evaluator_interrupted")
        self.assertEqual(report["counts"], {"attempted": 12, "successful": 7, "failed": 5, "reused": 0})
        self.assertEqual(evaluator.calls, [(i, False) for i in range(8)])
        self.assertEqual([row["error"]["stage"] for row in report["evaluations"][7:]], ["dispatch"] * 5)
        self.assertIsNone(report["winner"])
        self.assertIsNone(report["refit"])

    def test_branching_nonfinite_fitness_fails_one_attempt(self):
        class InvalidEvaluator(StubEvaluator):
            def evaluate(self, attempt_id, graph, *, refit=False):
                result = super().evaluate(attempt_id, graph, refit=refit)
                if attempt_id == 0:
                    result["fitness"] = float("nan")
                return result

        report = run_search(InvalidEvaluator(), seed=1, catalogue=self.catalogue, max_steps=0)
        self.assertEqual(report["counts"], {"attempted": 6, "successful": 5, "failed": 1, "reused": 0})
        self.assertEqual(report["evaluations"][0]["error"]["stage"], "score")
        self.assertEqual(report["winner"]["id"], 1)

    def test_branching_reproduction_failure_preserves_scores_without_a_winner(self):
        evaluator = StubEvaluator(fail_ids=range(6, 60))
        report = run_search(evaluator, seed=1, catalogue=self.catalogue, max_steps=1)
        self.assertEqual(report["stop_reason"], "optimizer_stopped")
        self.assertIn("Could not collect valid individuals", report["stop_detail"])
        self.assertEqual(report["counts"], {"attempted": 36, "successful": 6, "failed": 30, "reused": 0})
        self.assertIsNone(report["winner"])

    def test_branching_cli_binds_the_supplied_catalogue_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalogue_path = root / "graph-catalogue.json"
            output_path = root / "run.json"
            payload = (compact_json(self.catalogue) + "\n\n").encode()
            catalogue_path.write_bytes(payload)
            arguments = [
                "baseline.py", "--golem-root", str(root), "--fedot-root", str(root),
                "--split-manifest", str(root / "split.json"), "--branching-catalogue", str(catalogue_path),
                "--output", str(output_path), "--seed", "1",
            ]
            evaluator = StubEvaluator()
            with patch.object(sys, "argv", arguments), patch("baseline.Evaluator", return_value=evaluator) as factory:
                self.assertEqual(main(), 0)
            report = json.loads(output_path.read_bytes())
            self.assertEqual(factory.call_args.kwargs, {"branching": True})
            self.assertEqual(factory.call_args.args[-1], root / "split.json")
            self.assertEqual(report["manifest"]["catalogue_sha256"], hashlib.sha256(payload).hexdigest())
            self.assertEqual(report["manifest"]["max_attempts"], 60)
            self.assertEqual(report["manifest"]["max_steps"], 9)
            self.assertIsNone(report["refit"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--golem-root", type=Path, required=True)
    args = parser.parse_args()
    verify_checkout(args.golem_root, GOLEM_REVISION)
    sys.path.insert(0, str(args.golem_root.resolve()))
    with tempfile.TemporaryDirectory(prefix="fedot-baseline-check-") as directory:
        os.environ["MPLCONFIGDIR"] = directory
        verify_import("golem", args.golem_root)
        unittest.main(argv=[sys.argv[0]])
