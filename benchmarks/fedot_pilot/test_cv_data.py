import argparse
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cv_data import DISTINCT_DATASETS, TIMED_DATASETS, TIMED_POLICY, cv_folds, load_pins, prepare_suite, read_policy
from cv_data import validate_membership
from frozen_data import FrozenSplit, retained_source_rows


class CvDataTests(unittest.TestCase):
    def test_pins_and_development_only_loader(self):
        import numpy as np

        with tempfile.TemporaryDirectory() as directory:
            suite = Path(directory)
            pins = load_pins(self.pins)
            distinct = tuple(pins) == DISTINCT_DATASETS
            timed = tuple(pins) == TIMED_DATASETS
            prepare_suite(self.sources, self.pins, suite, Path(sys.executable) if timed or distinct else None)
            for dataset, pin in pins.items():
                work = suite / dataset
                (work / "sealed").rename(suite / f"{dataset}-removed")
                dev = work / "development"
                frozen = FrozenSplit(dev / "split.json")
                folds = cv_folds(frozen, dev / "folds.json", self.pins)
                self.assertEqual(len(folds), 5)
                features, labels = frozen.development()
                fit, test = (frozen.manifest["splits"][name] for name in ("development", "test"))
                if timed:
                    sizes = pin["partition_sizes"]
                    self.assertEqual((len(fit), len(test)), (sum(sizes["validation"]), sizes["test"]))
                    by_source = frozen.manifest["source_row_ids"]
                    self.assertEqual(by_source, sorted(set(by_source)))
                    self.assertEqual(len(by_source), pin["retained_row_count"])
                    if (boundary := pin["source_boundary"]) is not None:
                        self.assertTrue(all(by_source[row] < boundary for row in fit))
                        self.assertTrue(all(by_source[row] >= boundary for row in test))
                    expected = [pin["development_class_counts"][str(label)] for label in range(3)]
                    self.assertEqual(np.bincount(labels[fit]).tolist(), expected)
                    self.assertEqual(set(labels[fit]), {0, 1, 2})
                else:
                    self.assertEqual((len(fit), len(test)), (sum(pin["validation_sizes"]), pin["test_rows"]))
                self.assertTrue(np.all(np.isnan(features[test])))
                self.assertTrue(np.all(labels[test] == -1))
                if distinct or timed:
                    policy, policy_digest = read_policy(suite)
                    self.assertEqual(policy_digest, frozen.manifest["policy_sha256"])
                    if timed:
                        self.assertEqual({key: policy[key] for key in TIMED_POLICY}, TIMED_POLICY)
                        tampered = dict(frozen.manifest, source_row_ids=by_source[:-1])
                        with (patch.object(frozen, "manifest", tampered),
                              self.assertRaisesRegex(ValueError, "retained source row IDs")):
                            cv_folds(frozen, dev / "folds.json", self.pins)
                    original = (suite / "policy.json").read_bytes()
                    (suite / "policy.json").write_bytes(original + b"\n")
                    with self.assertRaisesRegex(ValueError, "policy fingerprint"):
                        cv_folds(frozen, dev / "folds.json", self.pins)
                    (suite / "policy.json").write_bytes(original)
                changed = json.loads((dev / "folds.json").read_bytes())
                changed["validation_folds"][0].pop()
                (dev / "folds.json").write_text(json.dumps(changed))
                with self.assertRaisesRegex(ValueError, "fingerprint"):
                    cv_folds(frozen, dev / "folds.json", self.pins)

    def test_fold_rejects_duplicate_and_leaked_rows(self):
        for folds in ([[0], [1], [1], [3], [4]], [[0], [1], [2], [3], [5]]):
            with self.assertRaisesRegex(ValueError, "without test rows"):
                validate_membership(folds, list(range(5)), [5])

    def test_duplicate_retention_checks_original_label_and_boundary(self):
        import numpy as np

        features = np.array([[2.0], [1.0], [1.0], [3.0]])
        self.assertEqual(retained_source_rows(features, np.array([5, 7, 7, 4]), 3).tolist(), [0, 1, 3])
        with self.assertRaisesRegex(ValueError, "conflicting original labels"):
            retained_source_rows(features, np.array([5, 7, 8, 4]))
        with self.assertRaisesRegex(ValueError, "cross the official partition"):
            retained_source_rows(features, np.array([5, 7, 7, 4]), 2)
        features[2, 0] = np.nan
        with self.assertRaisesRegex(ValueError, "must be finite"):
            retained_source_rows(features, np.array([5, 7, 7, 4]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--pins", type=Path, required=True)
    args = parser.parse_args()
    CvDataTests.sources, CvDataTests.pins = args.source_dir, args.pins
    unittest.main(argv=[sys.argv[0]])
