import argparse
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from cross_restart_data import replay_assignment, split_groups
from cv_data import (
    CROSS_RESTART_POLICY, CROSS_RESTART_SETTINGS, CV_PROFILE, REPLICATION_POLICY,
    cv_folds, finalist_harness_sha256, load_pins, sha,
)
from diversity_data import effective_groups


PINS = Path(__file__).resolve().parents[2] / "specs" / "011-cross-restart-cache" / "data"
REPLICATION = PINS.parents[1] / "012-core-evaluation-cache" / "data"


class CrossRestartDataTests(unittest.TestCase):
    source_dir = None

    def test_replication_rotates_only_development_groups(self):
        labels = [0] * 13 + [1] * 14
        groups = list(range(len(labels)))
        first, _ = split_groups(groups, labels, "first")
        repeated, folds = split_groups(groups, labels, "first", development_salt="repeat")
        self.assertEqual(first["test"], repeated["test"])
        self.assertEqual(len(first["confirmation"]), len(repeated["confirmation"]))
        self.assertLessEqual(repeated["confirmation"], first["search"])
        self.assertLessEqual(first["confirmation"], repeated["search"])
        self.assertEqual(set.union(*folds), repeated["search"])
        self.assertEqual(sum(map(len, folds)), len(repeated["search"]))
        self.assertTrue(all({labels[i] for i in fold} == {0, 1} for fold in folds))

    def test_replication_pins_preserve_the_original_test_groups_and_rows(self):
        original = json.loads((PINS / "sources.json").read_bytes())
        replica = json.loads((REPLICATION / "sources.json").read_bytes())
        self.assertEqual(list(original), list(replica))
        for dataset, entry in original.items():
            with self.subTest(dataset=dataset):
                old = json.loads((PINS / entry["manifest"]).read_bytes())
                new = json.loads((REPLICATION / replica[dataset]["manifest"]).read_bytes())
                for field in ("predictor_target_group_sha256", "row_map_sha256", "source_sha256"):
                    self.assertEqual(new[field], old[field])
                self.assertEqual(new["split_rule"]["original_splits_sha256"], old["splits_sha256"])
                earlier = json.loads((PINS / old["splits_file"]).read_bytes())
                current = json.loads((REPLICATION / new["splits_file"]).read_bytes())
                for left, right in ((earlier, current), (old["group_ids"], new["group_ids"])):
                    self.assertEqual(left["test"], right["test"])
                    self.assertLessEqual(set(right["confirmation"]), set(left["search"]))
                    self.assertLessEqual(set(left["confirmation"]), set(right["search"]))
                    self.assertNotEqual(left["validation_folds"], right["validation_folds"])

    def test_policy_binds_the_default_and_explicit_development_assignment(self):
        for policy, pins, other in ((REPLICATION_POLICY, REPLICATION, PINS),
                                    (CROSS_RESTART_POLICY, PINS, REPLICATION)):
            with TemporaryDirectory() as temp:
                root = Path(temp)
                payload = json.dumps({**policy, "rust_binary_sha256": "a" * 64,
                                      "harness_sha256": finalist_harness_sha256()}).encode()
                (root / "policy.json").write_bytes(payload)
                for dataset, pin in load_pins(pins).items():
                    folds = pins / pin["splits_file"]
                    assignment = json.loads(folds.read_bytes())
                    splits = {"development": assignment["search"], "test": assignment["test"],
                              "confirmation": assignment["confirmation"]}
                    frozen = SimpleNamespace(path=root / dataset / "development/split.json", manifest={
                        **CROSS_RESTART_SETTINGS, "dataset_id": dataset, "profile": CV_PROFILE,
                        "policy_sha256": sha(payload), "folds_sha256": pin["splits_sha256"],
                        "dataset_sha256": pin["source_sha256"], "splits": splits,
                        "n_rows": pin["source_row_count"],
                    })
                    self.assertEqual(len(cv_folds(frozen, folds)), 5)
                    self.assertEqual(cv_folds(frozen, folds), cv_folds(frozen, folds, pins))
                    with self.assertRaisesRegex(ValueError, "active policy"):
                        cv_folds(frozen, folds, other)

    def test_exact_duplicates_join_source_groups_before_splitting(self):
        labels = [0] * 12 + [1] * 12
        vectors = [(row,) for row in range(len(labels))]
        vectors[1] = vectors[0]
        groups = effective_groups(vectors, list(range(len(labels))))
        self.assertEqual(groups[0], groups[1])
        parts, folds = split_groups(groups, labels, "duplicate-test")
        self.assertEqual(sum(groups[0] in groups_in_part for groups_in_part in parts.values()), 1)
        self.assertLessEqual(sum(groups[0] in fold for fold in folds), 1)
        labels[1] = 1
        with self.assertRaisesRegex(ValueError, "duplicate links groups from different classes"):
            split_groups(groups, labels, "duplicate-test")

    def test_rejects_changed_archive_before_parsing(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "changed.zip"
            path.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "archive fingerprint"):
                replay_assignment(PINS, path, "dataset", {"dataset": "dataset", "source_sha256": "0" * 64})

    def test_pinned_sources_replay_group_disjoint_folds(self):
        if self.source_dir is None:
            self.skipTest("Use --source-dir for byte-for-byte archive replay")
        for pins in (PINS, REPLICATION):
            with self.subTest(pins=pins):
                self.check_archive_replay(pins)

    def check_archive_replay(self, pins):
        cohorts = json.loads((pins / "sources.json").read_bytes())
        self.assertEqual(list(cohorts), ["uci-parkinsons-replicated", "uci-anuran-calls"])
        for dataset, entry in cohorts.items():
            with self.subTest(dataset=dataset):
                manifest = (pins / entry["manifest"]).read_bytes()
                self.assertEqual(sha(manifest), entry["manifest_sha256"])
                pin = json.loads(manifest)
                split, frozen, features, labels, groups = replay_assignment(
                    pins, self.source_dir / entry["download_filename"], dataset, pin)
                self.assertEqual(sha(frozen), pin["splits_sha256"])
                self.assertEqual(features.shape, (pin["source_row_count"], pin["encoding"]["encoded_predictors"]))
                roles = [split["confirmation"], split["test"], *split["validation_folds"]]
                group_sets = [set(groups[rows]) for rows in roles]
                self.assertEqual(len(set.union(*group_sets)), sum(map(len, group_sets)))
                self.assertTrue(all(set(labels[rows]) == {0, 1} for rows in roles))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(add_help=False)
    cli.add_argument("--source-dir", type=Path)
    args, unittest_args = cli.parse_known_args()
    CrossRestartDataTests.source_dir = args.source_dir
    unittest.main(argv=[sys.argv[0], *unittest_args])
