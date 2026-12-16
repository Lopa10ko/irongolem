import argparse
import hashlib
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evaluator import Evaluator, graph_for, verify_checkout, verify_import
from frozen_data import FrozenSplit


class EvaluatorTests(unittest.TestCase):
    def test_pins_and_dataset(self):
        manifest = self.evaluator.manifest
        splits = manifest["splits"]
        self.assertEqual([len(splits[key]) for key in ("train", "validation", "test")],
                         [106, 36, 36])
        self.assertEqual(sorted(sum(splits.values(), [])), list(range(178)))
        for ids in splits.values():
            self.assertEqual(set(self.evaluator.targets[ids]), {0, 1, 2})
        self.assertEqual(len(manifest["dataset_sha256"]), 64)

    def test_wrong_checkout_and_import_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "revision"):
            verify_checkout(self.fedot_root, "a" * 40)
        with patch("evaluator.git", side_effect=[self.evaluator.manifest["fedot_revision"], " M data"]):
            with self.assertRaisesRegex(ValueError, "clean"):
                verify_checkout(self.fedot_root, self.evaluator.manifest["fedot_revision"])
        with self.assertRaisesRegex(ValueError, "import"):
            verify_import("fedot", self.golem_root)

    def test_restoration_fitting_and_rng(self):
        graph = graph_for("scaling", "logit", {"C": 0.75})
        rng_state = random.getstate()
        numpy_state = self.evaluator.np.random.get_state()
        torch_state = self.evaluator.torch.random.get_rng_state()
        result = self.evaluator.evaluate(0, graph, capture_graph=True)
        self.assertEqual(result["restored_graph"], graph)
        self.assertEqual(result["fit_rows"], self.evaluator.manifest["splits"]["train"])
        self.assertEqual(result["score_rows"], self.evaluator.manifest["splits"]["validation"])
        self.assertEqual(len(result["predictions"]), 36)
        self.assertTrue(result["fit_completed"])
        self.assertLess(result["fitness"], 0)
        self.assertEqual(rng_state, random.getstate())
        self.evaluator.np.testing.assert_equal(numpy_state, self.evaluator.np.random.get_state())
        self.evaluator.torch.testing.assert_close(torch_state, self.evaluator.torch.random.get_rng_state())

    def test_domain_and_fit_failures(self):
        invalid = self.evaluator.evaluate(1, graph_for("knn", "scaling"))
        self.assertEqual(invalid["error"]["stage"], "validation")
        self.assertIn("Root operation is not a model", invalid["error"]["message"])
        self.assertFalse(invalid["fit_started"])
        failed = self.evaluator.evaluate(2, graph_for("scaling", "logit", {"C": -1.0}))
        self.assertEqual(failed["error"]["stage"], "fit")
        self.assertTrue(failed["fit_started"])
        self.assertFalse(failed["fit_completed"])

    def test_scoring_error_is_distinct_from_zero(self):
        for value in (float("nan"), 0.0, RuntimeError("forced score error")):
            with patch.object(self.evaluator.metric, "metric") as metric:
                if isinstance(value, Exception):
                    metric.side_effect = value
                else:
                    metric.return_value = value
                result = self.evaluator.evaluate(3, graph_for("normalization", "knn"))
            self.assertTrue(result["fit_completed"])
            if value == 0.0:
                self.assertEqual(result["fitness"], 0.0)
                self.assertNotIn("error", result)
            else:
                self.assertEqual(result["error"]["stage"], "score")

    def test_frozen_search_can_run_with_test_file_absent(self):
        evaluator = self.evaluator
        splits = evaluator.splits
        rows = sorted(splits["train"] + splits["validation"])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "development.npz"
            evaluator.np.savez(
                path, rows=evaluator.np.asarray(rows),
                features=evaluator.features[rows], targets=evaluator.targets[rows],
            )
            manifest_path = path.with_name("split.json")
            manifest_path.write_text(json.dumps({
                "scikit_learn": "1.6.1", "splits": splits,
                "n_rows": len(evaluator.targets), "n_features": evaluator.features.shape[1],
                "partition_sha256": {
                    "development": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "test": "unused while the test partition is absent",
                },
            }))
            frozen = FrozenSplit(manifest_path)
            features, targets = frozen.development()
            graph = graph_for("scaling", "logit")
            with patch.multiple(evaluator, frozen=frozen, features=features, targets=targets):
                result = evaluator.evaluate(0, graph)
                self.assertIn("fitness", result)
                self.assertNotIn("holdout_opened_unix_ns", result)
                refit = evaluator.evaluate(0, graph, refit=True)
                self.assertTrue(refit["fit_completed"])
                self.assertIn("holdout_opened_unix_ns", refit)
                self.assertEqual(refit["error"]["stage"], "score")
                self.assertIn("FileNotFoundError", refit["error"]["message"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fedot-root", type=Path, required=True)
    parser.add_argument("--golem-root", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="fedot-evaluator-test-") as directory:
        EvaluatorTests.evaluator = Evaluator(args.fedot_root, args.golem_root, Path(directory))
        EvaluatorTests.fedot_root = args.fedot_root
        EvaluatorTests.golem_root = args.golem_root
        unittest.main(argv=[sys.argv[0]])
