import argparse
import io
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from cv_data import cv_folds, load_pins, read_policy
from diversity_data import effective_groups
from finalist_data import validate_assignment
from frozen_data import FrozenSplit, digest, read_partition
from quality_gate_data import (
    assignment_for, evenly_spaced, parse_watch_member, prepare_suite, read_parkinsons,
)

PIN_DIR = Path(__file__).resolve().parents[2] / "specs/009-cv-quality-gate/data"
WATCH_HEADER = b'''@relation test
@attribute "ACTIVITY" {A,B}
@attribute "XAVG" numeric
@attribute "class" {1600}
@data
'''
WATCH_ENCODING = {"class_column": "ACTIVITY", "metadata_group_column": "class",
                  "copy_columns_in_order": ["XAVG"]}


class QualityGateDataTests(unittest.TestCase):
    source_dir = None

    def test_watch_validates_metadata_shape_and_finite_predictors(self):
        self.assertEqual(parse_watch_member(WATCH_HEADER + b"A,1.25,1600\n", 1600, WATCH_ENCODING, {"A", "B"}),
                         [("A", (1.25,))])
        for header, body in (
            (WATCH_HEADER.replace(b"XAVG", b"ZAVG"), b"A,1,1600\n"),
            (WATCH_HEADER, b"A,1,1601\n"), (WATCH_HEADER, b"A,1\n"),
            (WATCH_HEADER, b"C,1,1600\n"), (WATCH_HEADER, b"A,nan,1600\n"),
        ):
            with self.subTest(header=header, body=body), self.assertRaises(ValueError):
                parse_watch_member(header + body, 1600, WATCH_ENCODING, {"A", "B"})

    def test_subject_sampling_includes_endpoints_and_preserves_small_groups(self):
        self.assertEqual(evenly_spaced(list(range(10)), 4), [0, 3, 6, 9])
        self.assertEqual(evenly_spaced([5, 6], 36), [5, 6])
        self.assertEqual(evenly_spaced([5], 36), [5])
        self.assertEqual(evenly_spaced([], 36), [])

    def test_parkinsons_rejects_changed_member(self):
        member = "parkinsons_updrs.data"
        payload = io.BytesIO()
        with ZipFile(payload, mode="w") as archive:
            archive.writestr(member, b"changed")
        with ZipFile(payload) as archive, self.assertRaisesRegex(ValueError, "Unexpected source fingerprint"):
            read_parkinsons(archive, {"record_member": member, "members_sha256": {member: "0" * 64}})

    def test_duplicate_groups_cannot_cross_roles_or_validation_folds(self):
        vectors = [(0,), (1,), (1,), (2,), (2,), (3,), (4,), (5,)]
        groups = effective_groups(vectors, [8, 8, 1, 1, 2, 3, 4, 4])
        self.assertEqual(groups, [1, 1, 1, 1, 1, 3, 4, 4])
        groups = np.repeat(np.arange(7), 2)
        targets = np.tile([0, 1], 7)
        parts = {"search": [0, 1, 2, 3, 4], "confirmation": [5], "test": [6]}
        folds = [[i] for i in range(5)]
        assignment = assignment_for("fixture", groups, parts, folds)
        validate_assignment(assignment, targets, groups, 2)
        for row in (2, 12):
            crossed = groups.copy()
            crossed[row] = 0
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "crosses a"):
                validate_assignment(assignment, targets, crossed, 2)
        targets[3] = 0
        with self.assertRaisesRegex(ValueError, "Missing class"):
            validate_assignment(assignment, targets, groups, 2)

    def test_prepare_validates_source_and_roots_before_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            (source / "uci-parkinsons-telemonitoring.zip").write_bytes(b"changed")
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
            suite, reserve, holdout = (root / name for name in ("suite", "reserve", "holdout"))
            prepare_suite(self.source_dir, PIN_DIR, suite, Path(sys.executable), reserve, holdout)
            policy, policy_hash = read_policy(suite)
            self.assertEqual((policy["mode"], policy["cv_margin"]), ("cv_quality_gate", "0.010"))
            for dataset, pin in load_pins(PIN_DIR).items():
                with self.subTest(dataset=dataset):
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
                    self.assertTrue(np.all(np.isnan(features[unused_rows])))
                    self.assertTrue(np.all(targets[unused_rows] == -1))
                    reserve_path = reserve / dataset / "confirmation.npz"
                    read_partition(reserve_path, "confirmation", manifest["partition_sha256"]["confirmation"],
                                   manifest["splits"]["confirmation"], manifest["n_features"])
                    for part in ("features", "labels"):
                        path = holdout / dataset / f"test-{part}.npz"
                        self.assertEqual(digest(path), manifest["partition_sha256"][f"test_{part}"])
                        with np.load(path, allow_pickle=False) as arrays:
                            self.assertEqual(arrays["rows"].tolist(), manifest["splits"]["test"])
                            if part == "labels":
                                self.assertNotIn("features", arrays.files)
                                self.assertEqual(np.unique(arrays["groups"]).tolist(), pin["group_ids"]["test"])
                            else:
                                self.assertNotIn("targets", arrays.files)
                    self.assertEqual([path.name for path in (suite / dataset).rglob("*.npz")], ["development.npz"])
                    self.assertEqual((work / "split.sha256").read_text().strip(), manifest["frozen_split_sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-dir", type=Path)
    args = parser.parse_args()
    QualityGateDataTests.source_dir = args.source_dir
    unittest.main(argv=[sys.argv[0]])
