import argparse
import json
import sys
import tempfile
import unittest
from pathlib import Path

from cv_data import DATASETS, cv_folds, prepare_suite, validate_membership
from frozen_data import FrozenSplit


class CvDataTests(unittest.TestCase):
    def test_pins_and_development_only_loader(self):
        import numpy as np

        with tempfile.TemporaryDirectory() as directory:
            suite = Path(directory)
            prepare_suite(self.sources, self.pins, suite)
            for dataset, expected in zip(DATASETS, ((7352, 2947), (3539, 885)), strict=True):
                work = suite / dataset
                (work / "sealed").rename(suite / f"{dataset}-removed")
                dev = work / "development"
                frozen = FrozenSplit(dev / "split.json")
                folds = cv_folds(frozen, dev / "folds.json", self.pins)
                self.assertEqual(len(folds), 5)
                features, labels = frozen.development()
                fit, test = (frozen.manifest["splits"][name] for name in ("development", "test"))
                self.assertEqual((len(fit), len(test)), expected)
                self.assertTrue(np.all(np.isnan(features[test])))
                self.assertTrue(np.all(labels[test] == -1))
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
