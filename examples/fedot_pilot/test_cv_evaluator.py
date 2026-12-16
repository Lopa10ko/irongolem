import argparse
import json
import os
import select
import signal
import sys
import tempfile
import unittest
from contextlib import nullcontext, suppress
from graphlib import TopologicalSorter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cv_data import row_hash
from evaluator import DeadlineReached, Evaluator, initial_graphs
from test_dag_evaluator import CASES, FAULTS, direct_operations, synthetic_fixture


def verify_live(args):
    with tempfile.TemporaryDirectory(prefix="fedot-cv-parity-") as directory:
        evaluator = Evaluator(args.fedot_root, args.golem_root, Path(directory),
                              args.development / "split.json", branching=True,
                              cv_path=args.development / "folds.json")
        report = json.loads(args.report.read_bytes())
        native = verify_dags(evaluator, report, args.development.parent.parent)
        return report, native


def verify_dags(evaluator, report, suite):
    from baseline import run_search
    from graph_catalogue import parse_catalogue
    from sklearn.metrics import f1_score
    from cv_data import CATALOGUE_SHA256

    records = report["evaluations"]
    assert report["manifest"]["folds_sha256"] == evaluator.manifest["folds_sha256"]
    assert report["manifest"]["frozen_split_sha256"] == evaluator.manifest["frozen_split_sha256"]
    assert len(records) == 2 * len(CASES) + len(FAULTS)
    def verify_predictions(graph, candidates):
        oof = {}
        for fold, rows in enumerate(evaluator.cv):
            score, labels, matrices = direct_operations(evaluator, graph, rows)
            expected = [item["label"] for item in labels]
            oof.update((item["row_id"], item["label"]) for item in labels)
            for record in candidates:
                slot = record["folds"][fold]
                assert slot["status"] == "scored" and slot["root_fit_invoked"] is True
                assert slot["node_fits"] == slot["node_predictions"] == len(graph["nodes"])
                assert slot["labels"] == expected and slot["root_matrices"] == matrices
                assert abs(slot["fitness"] - score) <= 1e-8
        dev = evaluator.splits["development"]
        assert sorted(oof) == dev
        expected = f1_score(evaluator.targets[dev], [oof[row] for row in dev], average="weighted")
        for record in candidates:
            assert abs(record["fitness"] + expected) <= 1e-8

    for i, graph in enumerate(CASES.values()):
        verify_predictions(graph, records[2 * i:2 * i + 2])
    for record, fault in zip(records[2 * len(CASES):], FAULTS, strict=True):
        assert "fitness" not in record and record["charged_slots"] == 5
        assert record["folds"][0]["status"] == "failed"
        assert record["folds"][0]["error"]["stage"] == ("score" if fault == "score_targets" else "fit")
        assert all(slot["status"] == "skipped" and not slot["root_fit_invoked"] for slot in record["folds"][1:])

    catalogue = parse_catalogue((suite / "graph-catalogue.json").read_bytes())
    timed = evaluator.manifest.get("mode") == "fixed_time"
    native = run_search(evaluator, 1, max_attempts=6, catalogue=catalogue, catalogue_sha256=CATALOGUE_SHA256,
                        capture_graph=timed)
    assert native["counts"]["charged_slots"] == native["counts"]["root_fit_invocations"] == 30, native["counts"]
    assert native["counts"]["successful"] == 6 and len(report["starters"]) == 6
    for rust, golem in zip(report["starters"], native["evaluations"], strict=True):
        assert abs(rust["fitness"] - golem["fitness"]) <= 1e-8
        for left, right in zip(rust["folds"], golem["folds"], strict=True):
            assert left["labels"] == right["labels"]
        if timed:
            graph = golem["graph"]
            incoming = {i: [] for i in range(len(graph["nodes"]))}
            for parent, child in graph["edges"]:
                incoming[child].append(parent)
            ordered = tuple(TopologicalSorter(incoming).static_order())
            indices = {node: i for i, node in enumerate(ordered)}
            verify_predictions({
                "nodes": [graph["nodes"][i] for i in ordered],
                "edges": [[indices[parent], indices[child]] for parent, child in graph["edges"]],
            }, (rust, golem))
    best_rust = min(report["starters"], key=lambda record: (record["fitness"], record["id"]))
    assert native["winner"]["id"] == best_rust["id"]
    print(f"Live CV parity passed for {evaluator.manifest['dataset_id']}: "
          f"five folds, direct FEDOT labels and F1, shuffled branches, failed folds, and both drivers' six starters.")
    return native


class FixtureJournal:
    deadline_ns = 100

    def __init__(self):
        self.now = 0
        self.events = []

    def before_deadline(self):
        return self.now < self.deadline_ns

    def emit(self, kind, *, only_before_deadline=False, **payload):
        if only_before_deadline and not self.before_deadline():
            return None
        self.events.append((kind, payload))
        return self.now


class CvEvaluatorTests(unittest.TestCase):
    def test_blocked_promotions_weights_both_binary_classes(self):
        from cv_data import BLOCKED_PROMOTIONS_MODE

        evaluator = self.evaluator
        data = evaluator.inputs([0, 1, 2, 3], False)
        targets, labels = [0, 0, 0, 1], [0, 0, 0, 0]
        with patch.dict(evaluator.manifest, suite_profile=BLOCKED_PROMOTIONS_MODE, n_classes=2):
            self.assertAlmostEqual(evaluator.measure(data, targets, labels), -9 / 14)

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

    def test_deadline_between_preprocessing_and_root_updates_confirmed_work(self):
        evaluator = self.evaluator
        graph = initial_graphs()[0]
        pipeline = evaluator.restore(graph)
        preprocessor = pipeline.root_node.nodes_from[0].operation
        fit = preprocessor.fit
        journal = FixtureJournal()

        def finish_at_deadline(*args, **kwargs):
            result = fit(*args, **kwargs)
            journal.now = journal.deadline_ns
            return result

        with (patch.object(evaluator, "journal", journal), patch.object(evaluator, "restore", return_value=pipeline),
              patch.object(preprocessor, "fit", side_effect=finish_at_deadline),
              patch.object(pipeline.root_node.operation, "fit") as root_fit):
            with self.assertRaises(DeadlineReached):
                evaluator.evaluate(1, graph)
            root_fit.assert_not_called()
        self.assertEqual([kind for kind, _ in journal.events], ["fold_start", "fold_end"])
        end = journal.events[1][1]
        self.assertEqual((end["id"], end["fold"], end["root_fit_invoked"], end["node_fits"]), (1, 0, False, 1))

    def test_process_killed_in_root_fit_leaves_fold_unconfirmed(self):
        evaluator = self.evaluator
        reader, writer = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(reader)

            class PipeJournal(FixtureJournal):
                def emit(self, kind, **payload):
                    os.write(writer, f"{kind}\n".encode())
                    return super().emit(kind, **payload)

            def blocked_fit(*_):
                os.write(writer, b"inside root fit\n")
                signal.pause()

            root = SimpleNamespace(nodes_from=[], operation=SimpleNamespace(fit=blocked_fit), parameters={})
            try:
                with (patch.object(evaluator, "journal", PipeJournal()), patch.object(evaluator, "fit_rng", nullcontext),
                      patch.object(evaluator, "restore", return_value=SimpleNamespace(root_node=root)),
                      patch.object(evaluator, "inputs", return_value=SimpleNamespace(target=[0]))):
                    evaluator.evaluate(1, initial_graphs()[0])
            finally:
                os._exit(1)
        os.close(writer)
        try:
            evidence = b""
            while b"inside root fit\n" not in evidence:
                self.assertTrue(select.select([reader], [], [], 5)[0], "Fixture never entered the root fit")
                self.assertTrue(chunk := os.read(reader, 4096), "Fixture exited before entering the root fit")
                evidence += chunk
        finally:
            with suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
            _, status = os.waitpid(pid, 0)
            evidence += os.read(reader, 4096)
            os.close(reader)
        self.assertEqual(os.waitstatus_to_exitcode(status), -signal.SIGKILL)
        self.assertEqual(evidence, b"fold_start\ninside root fit\n")

    def test_native_timed_search_continues_past_fit_caps_and_rejects_late_fitness(self):
        from baseline import run_search
        from golem.core.optimisers.genetic.evaluation import SequentialDispatcher
        from graph_catalogue import build_catalogue

        evaluator = self.evaluator
        journal = FixtureJournal()
        native_apply = SequentialDispatcher.apply_evaluation_results
        exposed = []

        def collect_scores(individuals, results):
            exposed.extend(result.fitness.values[0] for result in results if result and result.fitness.valid)
            return native_apply(individuals, results)

        def evaluate(attempt_id, graph):
            late = attempt_id == 66
            if late:
                journal.now = journal.deadline_ns + 1
            score = -1.0 if late else 0.0
            slots = [{
                **{key: value for key, value in fold.items() if key != "score_rows"},
                "status": "scored", "root_fit_invoked": True, "node_fits": len(graph["nodes"]),
                "fit_seconds": 0.0, "score_seconds": 0.0, "fitness": score,
                "labels": ((evaluator.targets[fold["score_rows"]] + (0 if late else 1)) %
                           evaluator.manifest["n_classes"]).tolist(),
            } for fold in evaluator.manifest["cv_folds"]]
            return {"id": attempt_id, "folds": slots, "charged_slots": len(slots), "fitness": score}

        with (patch.dict(evaluator.manifest, mode="fixed_time"), patch.object(evaluator, "evaluate", evaluate),
              patch.object(SequentialDispatcher, "apply_evaluation_results", staticmethod(collect_scores))):
            self.assertEqual(run_search(evaluator, 1, catalogue=build_catalogue(), journal=journal), 0)
        admissions = [event for kind, event in journal.events if kind == "admit"]
        self.assertEqual([event["id"] for event in admissions], list(range(67)))
        self.assertGreater(admissions[-1]["generation"], 9)
        outcomes = [event["result"]["fitness"] for kind, event in journal.events if kind == "outcome"]
        self.assertEqual(outcomes, [0.0] * 66 + [-1.0])
        self.assertEqual(exposed, [0.0] * 66)
        self.assertEqual(journal.events[-1][1]["reason"], "deadline")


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
