import argparse
import json
import sys
import tempfile
import unittest
from pathlib import Path

from branching_benchmark import load_inputs
from frozen_data import FrozenSplit, OPTDIGITS_SPLIT_SHA256, STEEL_SPLITS, freeze_optdigits, freeze_steel


class FrozenDataTests(unittest.TestCase):
    def test_locked_split_and_development_only_loader(self):
        import numpy as np

        for number, (seeds, expected_hash) in STEEL_SPLITS.items():
            with self.subTest(split=number), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                frozen = FrozenSplit(freeze_steel(self.archive, root, split_number=number))
                self.assertEqual(frozen.manifest["split_seeds"], seeds)
                self.assertEqual(frozen.manifest["split_sha256"], expected_hash)
                splits = frozen.manifest["splits"]
                self.assertEqual({key: len(rows) for key, rows in splits.items()},
                                 {"train": 1164, "validation": 388, "test": 389})
                self.assertEqual(sorted(sum(splits.values(), [])), list(range(1941)))
                for counts in frozen.manifest["class_counts"].values():
                    self.assertEqual(len(counts), 7)
                    self.assertTrue(all(counts))
                (root / "sealed").rename(root / "removed-from-run")
                features, labels = frozen.development()
                self.assertTrue(np.all(np.isnan(features[splits["test"]])))
                self.assertTrue(np.all(labels[splits["test"]] == -1))
                self.assertTrue(np.all(np.isfinite(features[splits["train"]])))
                swapped = json.loads(frozen.path.read_bytes())
                other_split = 2 if number == 1 else 1
                swapped["split_seeds"] = STEEL_SPLITS[other_split][0]
                frozen.path.write_text(json.dumps(swapped))
                with self.assertRaisesRegex(ValueError, "pinned dataset and split"):
                    load_inputs(frozen.path.parent, root / "unused.json")

    def test_optdigits_uses_the_official_test_rows(self):
        import numpy as np

        if self.optdigits_archive is None:
            self.skipTest("An Optical Digits archive was not supplied")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            frozen = FrozenSplit(freeze_optdigits(self.optdigits_archive, root))
            self.assertEqual(frozen.manifest["split_sha256"], OPTDIGITS_SPLIT_SHA256)
            self.assertEqual(frozen.manifest["split_seeds"], {"test": None, "validation": 43})
            splits = frozen.manifest["splits"]
            self.assertEqual(splits["test"], list(range(3823, 5620)))
            self.assertEqual(sorted(splits["train"] + splits["validation"]), list(range(3823)))
            self.assertEqual((len(splits["train"]), len(splits["validation"])), (2867, 956))
            (root / "sealed").rename(root / "removed-from-run")
            features, labels = frozen.development()
            self.assertEqual(features.shape, (5620, 64))
            self.assertTrue(np.all(np.isnan(features[splits["test"]])))
            self.assertTrue(np.all(labels[splits["test"]] == -1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--steel-archive", type=Path, required=True)
    parser.add_argument("--optdigits-archive", type=Path)
    args = parser.parse_args()
    FrozenDataTests.archive = args.steel_archive
    FrozenDataTests.optdigits_archive = args.optdigits_archive
    unittest.main(argv=[sys.argv[0]])
