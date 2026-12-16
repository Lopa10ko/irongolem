import argparse
import hashlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from cv_data import cv_folds, load_pins, read_policy
from diversity_data import effective_groups, emg_samples, prepare_suite, read_emg
from frozen_data import FrozenSplit, digest

PIN_DIR = Path(__file__).resolve().parents[2] / "specs/008-diversity-aware-shortlisting/data"
HEADER = b"time channel1 channel2 channel3 channel4 channel5 channel6 channel7 channel8 class\n"
SAMPLE = b"1 -3e-05 2e-05 0 0 0 0 0 0 2\n"


class DiversityDataTests(unittest.TestCase):
    source_dir = None

    def test_equal_predictors_join_groups_transitively(self):
        predictors = [(1,), (1,), (2,), (2,), (3,), (4,), (4,)]
        groups = [8, 2, 8, 1, 4, 9, 9]
        self.assertEqual(effective_groups(predictors, groups), [1, 1, 1, 1, 4, 9, 9])

    def test_emg_accepts_only_the_pinned_unlabelled_trailing_row(self):
        incomplete = b"2 -3e-05 2e-05 0 0 0 0 0 0\n"
        truncated = HEADER + SAMPLE + incomplete
        samples, labels, source_rows = emg_samples(truncated, [1], 100_000)
        self.assertEqual(samples.tolist(), [[-3, 2, 0, 0, 0, 0, 0, 0]])
        self.assertEqual(labels.tolist(), [2])
        self.assertEqual(source_rows, 2)
        for data, exclusions in ((truncated, []), (truncated, [0]), (HEADER + SAMPLE * 2, [1])):
            with self.subTest(data=data, exclusions=exclusions), self.assertRaises(ValueError):
                emg_samples(data, exclusions, 100_000)
        with self.assertRaisesRegex(ValueError, "amplitude"):
            emg_samples(HEADER + SAMPLE.replace(b"-3e-05", b"-3e-06"), [], 100_000)

    def test_emg_rejects_changed_member(self):
        member = "EMG_data_for_gestures-master/01/1_raw_data_00.txt"
        payload = io.BytesIO()
        with ZipFile(payload, mode="w") as archive:
            archive.writestr(member, HEADER + SAMPLE)
        with self.assertRaisesRegex(ValueError, "Unexpected source fingerprint"):
            read_emg(payload.getvalue(), {"raw_recordings": 1, "members_sha256": {member: "0" * 64}})

    def test_prepare_validates_source_and_roots_before_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            (source / "uci-emg-gestures.zip").write_bytes(b"changed")
            suite, reserve, holdout = (root / name for name in ("suite", "reserve", "holdout"))
            with self.assertRaisesRegex(ValueError, "separate"):
                prepare_suite(source, PIN_DIR, suite, Path(sys.executable), suite / "reserve", holdout)
            with self.assertRaisesRegex(ValueError, "source fingerprint"):
                prepare_suite(source, PIN_DIR, suite, Path(sys.executable), reserve, holdout)
            self.assertTrue(all(not path.exists() for path in (suite, reserve, holdout)))

    def test_official_sources_replay_and_isolate_partitions(self):
        if self.source_dir is None:
            self.skipTest("Run with --source-dir for the pinned UCI source replay")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            suite, reserve, holdout = [root / name for name in ("suite", "reserve", "holdout")]
            prepare_suite(self.source_dir, PIN_DIR, suite, Path(sys.executable), reserve, holdout)
            policy, policy_hash = read_policy(suite)
            self.assertEqual(policy["mode"], "diversity_shortlisting")
            for dataset, pin in load_pins(PIN_DIR).items():
                work = suite / dataset / "development"
                split = FrozenSplit(work / "split.json")
                manifest = split.manifest
                self.assertEqual(manifest["policy_sha256"], policy_hash)
                self.assertEqual(manifest["dataset_sha256"], pin["source_sha256"])
                self.assertEqual(digest(work / "folds.json"), pin["splits_sha256"])
                self.assertEqual((work / "folds.json").read_bytes(), (PIN_DIR / pin["splits_file"]).read_bytes())
                folds = cv_folds(split, work / "folds.json", PIN_DIR)
                self.assertEqual([len(val) for _, val in folds], pin["partition_sizes"]["validation_folds"])
                for role in ("confirmation", "test"):
                    with self.assertRaisesRegex(ValueError, "Unknown local partition"):
                        split.partition(role)
                unused_rows = manifest["splits"]["confirmation"] + manifest["splits"]["test"]
                features, targets = split.development()
                self.assertTrue(np.all(np.isnan(features[unused_rows])) and np.all(targets[unused_rows] == -1))
                for path in (reserve / dataset / "confirmation.npz", holdout / dataset / "test-features.npz",
                             holdout / dataset / "test-labels.npz"):
                    self.assertTrue(path.is_file())
                    self.assertFalse(list(suite.rglob(path.name)))
                self.assertEqual(hashlib.sha256((work / "split.json").read_bytes()).hexdigest(),
                                 manifest["frozen_split_sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-dir", type=Path)
    args = parser.parse_args()
    DiversityDataTests.source_dir = args.source_dir
    unittest.main(argv=[sys.argv[0]])
