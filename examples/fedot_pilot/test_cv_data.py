import argparse
import json
import sys
import tempfile
import unittest
from pathlib import Path

from cv_data import DISTINCT_DATASETS, cv_folds, load_pins, prepare_suite, read_policy, validate_membership
from frozen_data import FrozenSplit


class CvDataTests(unittest.TestCase):
    def test_pins_and_development_only_loader(self):
        import numpy as np

        with tempfile.TemporaryDirectory() as directory:
            suite = Path(directory)
            pins = load_pins(self.pins)
            distinct = tuple(pins) == DISTINCT_DATASETS
            prepare_suite(self.sources, self.pins, suite, Path(sys.executable) if distinct else None)
            for dataset, pin in pins.items():
                work = suite / dataset
                (work / "sealed").rename(suite / f"{dataset}-removed")
                dev = work / "development"
                frozen = FrozenSplit(dev / "split.json")
                folds = cv_folds(frozen, dev / "folds.json", self.pins)
                self.assertEqual(len(folds), 5)
                features, labels = frozen.development()
                fit, test = (frozen.manifest["splits"][name] for name in ("development", "test"))
                self.assertEqual((len(fit), len(test)), (sum(pin["validation_sizes"]), pin["test_rows"]))
                self.assertTrue(np.all(np.isnan(features[test])))
                self.assertTrue(np.all(labels[test] == -1))
                if distinct:
                    self.assertEqual(read_policy(suite)[1], frozen.manifest["policy_sha256"])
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--pins", type=Path, required=True)
    args = parser.parse_args()
    CvDataTests.sources, CvDataTests.pins = args.source_dir, args.pins
    unittest.main(argv=[sys.argv[0]])
