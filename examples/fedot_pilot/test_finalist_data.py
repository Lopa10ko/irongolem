import argparse
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from cv_data import cv_folds, load_pins, read_policy
from finalist_data import DATASETS, PIN_DIR, open_confirmation, prepare_suite, validate_assignment
from frozen_data import FrozenSplit, digest


class FinalistDataTests(unittest.TestCase):
    def test_assignment_rejects_overlap_group_crossing_and_missing_classes(self):
        targets = np.array([0, 1, 2] * 7)
        groups = np.arange(len(targets))
        folds = [list(range(index, index + 3)) for index in range(0, 15, 3)]
        assignment = dict(search=list(range(15)), confirmation=[15, 16, 17], test=[18, 19, 20],
                          validation_folds=folds)
        validate_assignment(assignment, targets, groups, 3)

        with self.assertRaisesRegex(ValueError, "source rows"):
            validate_assignment({**assignment, "test": [17, 19, 20]}, targets, groups, 3)
        for separated in ((1, 5), (1, 19), (17, 20)):
            with self.subTest(separated=separated):
                moved = groups.copy()
                moved[separated[1]] = moved[separated[0]]
                with self.assertRaisesRegex(ValueError, "group crosses"):
                    validate_assignment(assignment, targets, moved, 3)
        missing = targets.copy()
        missing[17] = 1
        with self.assertRaisesRegex(ValueError, "Missing class"):
            validate_assignment(assignment, missing, groups, 3)

    def test_prepare_rejects_source_change_before_staging(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            (source / "uci-cmc.zip").write_bytes(b"changed")
            outputs = [root / name for name in ("suite", "reserved", "holdout")]
            with self.assertRaisesRegex(ValueError, "archive fingerprint"):
                prepare_suite(source, PIN_DIR, outputs[0], Path(sys.executable), *outputs[1:])
            self.assertTrue(all(not path.exists() for path in outputs))

    def test_live_source_archives_replay_and_isolated_partitions(self):
        if self.source_dir is None:
            self.skipTest("Run with --source-dir for the pinned UCI archive replay")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            suite, reserve, holdout = [root / name for name in ("suite", "reserved", "holdout")]
            prepare_suite(self.source_dir, PIN_DIR, suite, Path(sys.executable), reserve, holdout)
            policy, policy_hash = read_policy(suite)
            self.assertEqual(tuple(policy["datasets"]), DATASETS)
            self.assertEqual(policy["mode"], "finalist_confirmation")
            self.assertEqual(digest(suite / "graph-catalogue.json"), policy["catalogue_sha256"])
            for dataset, pin in load_pins(PIN_DIR).items():
                work = suite / dataset / "development"
                frozen = FrozenSplit(work / "split.json")
                manifest = frozen.manifest
                self.assertEqual(manifest["policy_sha256"], policy_hash)
                self.assertEqual(manifest["suite_profile"], "finalist_confirmation")
                self.assertEqual(manifest["folds_sha256"], pin["splits_sha256"])
                splits = manifest["splits"]
                rows = splits["development"]
                expected = pin["partition_sizes"]
                self.assertEqual((len(rows), len(splits["confirmation"]), len(splits["test"])),
                                 (expected["search"], expected["confirmation"], expected["test"]))
                sealed_paths = [reserve / dataset / "confirmation.npz", holdout / dataset / "test-features.npz",
                                holdout / dataset / "test-labels.npz"]
                for path in sealed_paths:
                    self.assertTrue(path.is_file())
                    self.assertFalse(list(suite.rglob(path.name)))
                for role in ("confirmation", "test", "unknown"):
                    with self.assertRaisesRegex(ValueError, "Unknown local partition"):
                        frozen.partition(role)
                folds = cv_folds(frozen, work / "folds.json")
                self.assertEqual([len(val) for _, val in folds], expected["validation_folds"])
                self.assertEqual(sorted(idx for _, val in folds for idx in val), rows)
                features, labels = frozen.development()
                unseen = splits["confirmation"] + splits["test"]
                self.assertTrue(np.all(np.isnan(features[unseen])) and np.all(labels[unseen] == -1))
                with (patch.object(frozen, "manifest", {**manifest, "splits": {**splits, "confirmation": rows}}),
                      self.assertRaisesRegex(ValueError, "split does not match")):
                    cv_folds(frozen, work / "folds.json")
                folds_path = work / "folds.json"
                folds_path.write_bytes(folds_path.read_bytes() + b"\n")
                with self.assertRaisesRegex(ValueError, "fold fingerprints"):
                    cv_folds(frozen, folds_path)
                reserve_features, reserve_labels = open_confirmation(reserve, manifest)
                self.assertEqual(reserve_features.shape, (expected["confirmation"], pin["encoded_predictors"]))
                self.assertEqual(len(reserve_labels), expected["confirmation"])
                self.assertEqual(set(reserve_labels), set(range(manifest["n_classes"])))
                path = sealed_paths[0]
                path.write_bytes(path.read_bytes() + b"tampered")
                with self.assertRaisesRegex(ValueError, "partition does not match"):
                    open_confirmation(reserve, manifest)
                with np.load(sealed_paths[-1], allow_pickle=False) as arrays:
                    self.assertEqual(len(set(arrays["groups"])), pin["group_counts"]["test"])


FinalistDataTests.source_dir = None

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-dir", type=Path)
    args = parser.parse_args()
    FinalistDataTests.source_dir = args.source_dir
    unittest.main(argv=[sys.argv[0]])
