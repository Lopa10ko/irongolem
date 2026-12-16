import argparse
import io
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np

from blocked_promotions_data import read_table, prepare_suite
from cv_data import BLOCKED_PROMOTIONS_PIN_DIR, cv_folds, load_pins, read_policy, sha
from diversity_data import effective_groups
from finalist_data import validate_assignment
from frozen_data import FrozenSplit


class BlockedPromotionsDataTests(unittest.TestCase):
    source_dir = None

    def test_table_rejects_changed_member_and_missing_columns(self):
        blob = io.BytesIO()
        member = "sequence.csv"
        payload = b"RSS_anchor1,RSS_anchor2\n1,2\n"
        with ZipFile(blob, "w") as archive:
            archive.writestr(member, payload)
        with ZipFile(blob) as archive:
            self.assertEqual(read_table(archive, member, sha(payload), ["RSS_anchor1", "RSS_anchor2"]), [["1", "2"]])
            with self.assertRaisesRegex(ValueError, "source fingerprint"):
                read_table(archive, member, "0" * 64, ["RSS_anchor1", "RSS_anchor2"])
            with self.assertRaisesRegex(ValueError, "columns"):
                read_table(archive, member, sha(payload), ["RSS_anchor1", "RSS_anchor2", "RSS_anchor3"])

    def test_duplicate_link_and_missing_fold_class_fail_assignment(self):
        groups = list(range(8))
        assignment = {"search": [0, 1, 2, 3], "confirmation": [4, 5], "test": [6, 7],
                      "validation_folds": [[0], [1], [2], [3], []]}
        with self.assertRaisesRegex(ValueError, "folds must partition"):
            validate_assignment(assignment, np.tile([0, 1], 4), np.asarray(groups), 2)
        groups = np.repeat(np.arange(7), 2)
        targets = np.tile([0, 1], 7)
        assignment = {"search": list(range(10)), "confirmation": [10, 11], "test": [12, 13],
                      "validation_folds": [[i, i+1] for i in range(0, 10, 2)]}
        vectors = [(row,) if row != 10 else (0,) for row in range(14)]
        linked = np.asarray(effective_groups(vectors, groups.tolist()))
        with self.assertRaisesRegex(ValueError, "crosses a partition"):
            validate_assignment(assignment, targets, linked, 2)
        targets[3] = 0
        with self.assertRaisesRegex(ValueError, "Missing class"):
            validate_assignment(assignment, targets, groups, 2)

    def test_prepare_rejects_nested_and_redirected_roots(self):
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            source, suite, reserve, holdout = (root / name for name in ("source", "suite", "reserve", "holdout"))
            with self.assertRaisesRegex(ValueError, "separate"):
                prepare_suite(source, BLOCKED_PROMOTIONS_PIN_DIR, suite, sys.executable, reserve, suite / "holdout")
            reserve.symlink_to(holdout)
            with self.assertRaisesRegex(ValueError, "redirected"):
                prepare_suite(source, BLOCKED_PROMOTIONS_PIN_DIR, suite, sys.executable, reserve, holdout)
            self.assertFalse(suite.exists())

    def test_pinned_sources_stage_disjoint_row_roles(self):
        if self.source_dir is None:
            self.skipTest("Use --source-dir for byte-for-byte archive replay")
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            suite, reserve, holdout = (root / name for name in ("suite", "reserve", "holdout"))
            prepare_suite(self.source_dir.resolve(), BLOCKED_PROMOTIONS_PIN_DIR, suite, sys.executable, reserve, holdout)
            policy, policy_sha = read_policy(suite)
            self.assertEqual((policy["mode"], policy["cv_margin"]), ("blocked_promotions", "0.010"))
            for dataset, pin in load_pins(BLOCKED_PROMOTIONS_PIN_DIR).items():
                dev = suite / dataset / "development"
                frozen = FrozenSplit(dev / "split.json")
                manifest = frozen.manifest
                self.assertEqual(manifest["reserve_root"], str(reserve))
                self.assertEqual(manifest["policy_sha256"], policy_sha)
                self.assertEqual((dev / "folds.json").read_bytes(),
                                 (BLOCKED_PROMOTIONS_PIN_DIR / pin["splits_file"]).read_bytes())
                folds = cv_folds(frozen, dev / "folds.json")
                self.assertEqual([len(val) for _, val in folds], pin["partition_sizes"]["validation_folds"])
                missing = manifest["splits"]["confirmation"] + manifest["splits"]["test"]
                features, labels = frozen.development()
                self.assertTrue(np.all(np.isnan(features[missing])))
                self.assertTrue(np.all(labels[missing] == -1))
                self.assertEqual(sorted(p.name for p in (holdout / dataset).iterdir()),
                                 ["test-features.npz", "test-labels.npz"])
                self.assertEqual([p.name for p in (suite / dataset).rglob("*.npz")], ["development.npz"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-dir", type=Path)
    BlockedPromotionsDataTests.source_dir = parser.parse_args().source_dir
    unittest.main(argv=[sys.argv[0]])
