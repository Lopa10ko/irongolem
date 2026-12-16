import argparse
import hashlib
import io
import json
import random
import sys
import tempfile
import unittest
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from evaluator import Evaluator

CASES = json.loads(Path(__file__).with_name("dag-fixtures.json").read_text())
FAULTS = ("missing", "duplicate", "fit_targets", "score_targets")


def synthetic_fixture(directory):
    import numpy as np
    from sklearn import __version__

    rng = np.random.default_rng(20261207)
    labels = np.arange(147) % 7
    features = rng.normal(size=(len(labels), 27))
    features[:, 0] += labels / 2
    features[:, 1] += (labels % 3) * 2
    features[:, 2] += labels * features[:, 3] / 3
    directory.mkdir(parents=True, exist_ok=True)
    data = directory / "development.npz"
    np.savez(data, rows=np.arange(147), features=features, targets=labels)
    manifest = directory / "split.json"
    manifest.write_text(json.dumps({
        "dataset": "synthetic DAG parity",
        "scikit_learn": __version__, "n_rows": 154, "n_features": 27, "n_classes": 7,
        "splits": {"train": list(range(105)), "validation": list(range(105, 147)),
                   "test": list(range(147, 154))},
        "partition_sha256": {"development": hashlib.sha256(data.read_bytes()).hexdigest()},
    }))
    return manifest


def direct_operations(evaluator, graph, rows=None):
    """Fixed fixture oracle. Assemble expected feature blocks directly in numpy."""
    from fedot.core.composer.metrics import F1
    from fedot.core.data.tensor_data.tensor_data import TensorData
    from fedot.core.pipelines.node import PipelineNode
    from fedot.core.pipelines.pipeline import Pipeline
    from fedot.core.pipelines.verification import verify_pipeline
    from fedot.core.repository.dataset_types import DataTypesEnum
    from sklearn.metrics import f1_score
    from cv_data import BLOCKED_PROMOTIONS_MODE

    np, torch = evaluator.np, evaluator.torch
    nodes = []
    parents = [[parent for parent, child in graph["edges"] if child == i]
               for i in range(len(graph["nodes"]))]
    for node, incoming in zip(graph["nodes"], parents, strict=True):
        nodes.append(PipelineNode(node["name"], nodes_from=[nodes[i] for i in incoming]))
    pipeline = Pipeline(nodes[-1])
    assert verify_pipeline(pipeline, task_type=evaluator.task.task_type, raise_on_failure=True)
    pipeline.replace_n_jobs_in_nodes(1)
    fit_ids, score_ids = rows if rows is not None else (evaluator.splits[key] for key in ("train", "validation"))
    fitted, training, scored, root_matrices = [], [], [], {}

    def joined(index, outputs, ids, fitting):
        ordered = sorted(parents[index], key=lambda i: nodes[i].descriptive_id)
        if not ordered:
            return evaluator.inputs(ids, fitting)
        assert all(np.array_equal(outputs[p].idx, ids) for p in ordered)
        features = np.concatenate([outputs[p].predict for p in ordered], axis=1)
        if index == len(nodes) - 1:
            root_matrices["fit" if fitting else "predict"] = {
                "shape": list(features.shape),
                "sha256": hashlib.sha256(features.astype("<f8").tobytes()).hexdigest(),
            }
        return evaluator.input_data(ids, features, evaluator.targets[ids] if fitting else None)

    with evaluator.fit_rng():
        for index, node in enumerate(nodes):
            state, output = node.operation.fit(node.parameters, joined(index, training, fit_ids, True))
            fitted.append(state)
            training.append(output)
        for index, node in enumerate(nodes):
            inputs = joined(index, scored, score_ids, False)
            assert inputs.target is None
            mode = "labels" if index == len(nodes) - 1 else "default"
            scored.append(node.operation.predict(fitted[index], inputs, params=node.parameters, output_mode=mode))
    labels = scored[-1].predict.reshape(-1)
    assert np.array_equal(scored[-1].idx, score_ids)
    reference = TensorData(features=torch.as_tensor(evaluator.features[score_ids]),
                           target=torch.as_tensor(evaluator.targets[score_ids]),
                           idx=np.asarray(score_ids), task=evaluator.task, data_type=DataTypesEnum.tabular)
    expected = -f1_score(evaluator.targets[score_ids], labels, average="weighted")
    if evaluator.manifest.get("suite_profile") == BLOCKED_PROMOTIONS_MODE and evaluator.manifest["n_classes"] == 2:
        fitness = expected
    else:
        fitness = F1.metric(reference, replace(reference, target=None, predict=torch.as_tensor(labels)))
    assert abs(fitness - expected) <= 1e-8
    return fitness, [{"row_id": row, "label": int(label)} for row, label in zip(score_ids, labels)], root_matrices


def verify_cases(evaluator, outcomes):
    cases = outcomes[:len(CASES) * 2]
    assert len(cases) == len(CASES) * 2
    for i, (name, graph) in enumerate(CASES.items()):
        fitness, labels, matrices = direct_operations(evaluator, graph)
        clean, shuffled = cases[i * 2:i * 2 + 2]
        for result in (clean, shuffled):
            assert result["predictions"] == labels, name
            assert abs(result["fitness"] - fitness) <= 1e-8, name
            assert result["root_matrices"] == matrices, name
            assert result["node_fits"] == len(graph["nodes"]), name
            assert result["node_predictions"] == len(graph["nodes"]), name
        if name in ("independent_branches", "shared_ancestor"):
            assert shuffled["shuffled_inputs"] == 2, name
    failures = outcomes[len(cases):]
    assert len(failures) == len(FAULTS)
    for result, fault in zip(failures, FAULTS):
        assert result["error"]["stage"] == ("score" if fault == "score_targets" else "fit"), result
        assert {"missing": "unique expected IDs", "duplicate": "unique expected IDs",
                "fit_targets": "fitting targets", "score_targets": "scoring targets"}[fault] in result["error"]["message"]


class DagTests(unittest.TestCase):
    def test_branching_worker_rejects_a_refit_request(self):
        from worker import serve

        frame = b'{"kind":"refit_selected","request_id":0}\n'
        replies = []
        with patch("worker.sys.stdin") as stdin:
            stdin.buffer = io.BytesIO(frame)
            with self.assertRaisesRegex(ValueError, "development-only"):
                serve(self.evaluator, replies.append)
        self.assertEqual([reply["kind"] for reply in replies], ["ready"])

    def test_alignment_is_required_and_restores_native_feature_blocks(self):
        from fedot.core.data.merge.data_merger import DataMerger
        from dag_evaluator import merge_parents, take_rows

        evaluator = self.evaluator
        raw = evaluator.inputs(evaluator.splits["train"], True)
        pipeline = evaluator.restore(CASES["independent_branches"])
        outputs = [node.operation.fit(node.parameters, deepcopy(raw))[1]
                   for node in pipeline.root_node.nodes_from]
        expected = DataMerger.get(deepcopy(outputs)).merge()
        outputs[0] = take_rows(outputs[0], evaluator.np.arange(len(raw.idx))[::-1])
        corrupted = DataMerger.get(deepcopy(outputs)).merge()
        self.assertFalse(evaluator.np.array_equal(expected.features, corrupted.features))
        aligned = merge_parents(outputs, raw, True)
        evaluator.np.testing.assert_array_equal(expected.features, aligned.features)
        evaluator.np.testing.assert_array_equal(raw.idx, aligned.idx)

    def test_dag_matches_direct_operations(self):
        state = random.getstate()
        results = [self.evaluator.evaluate(0, graph, capture_graph=True, row_fault=fault)
                   for graph in CASES.values() for fault in (None, "shuffle")]
        results += [self.evaluator.evaluate(0, CASES["shared_ancestor"], row_fault=fault) for fault in FAULTS]
        verify_cases(self.evaluator, results)
        self.assertEqual(random.getstate(), state)

    def test_polynomial_fit_is_independent_of_the_search_seed(self):
        from golem.utilities.random import RandomStateHandler

        original_seed = RandomStateHandler.MODEL_FITTING_SEED
        graph = CASES["polynomial_starter"]
        results = []
        try:
            for seed in (1, 10):
                RandomStateHandler.MODEL_FITTING_SEED = seed
                result = self.evaluator.evaluate(0, graph, capture_graph=True)
                self.assertEqual(RandomStateHandler.MODEL_FITTING_SEED, seed)
                self.assertNotIn("error", result)
                results.append(result)
        finally:
            RandomStateHandler.MODEL_FITTING_SEED = original_seed
        for key in ("root_matrices", "predictions", "fitness"):
            self.assertEqual(results[0][key], results[1][key])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fedot-root", type=Path, required=True)
    parser.add_argument("--golem-root", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="fedot-dag-test-") as directory:
        path = Path(directory)
        manifest = synthetic_fixture(path)
        DagTests.evaluator = Evaluator(args.fedot_root, args.golem_root, path / "cache",
                                       manifest, branching=True)
        unittest.main(argv=[sys.argv[0]])
