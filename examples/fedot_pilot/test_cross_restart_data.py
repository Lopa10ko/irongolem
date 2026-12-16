import argparse
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from cross_restart_data import replay_assignment, split_groups
from cv_data import sha
from diversity_data import effective_groups


PINS = Path(__file__).resolve().parents[2] / "specs" / "011-cross-restart-cache" / "data"


class CrossRestartDataTests(unittest.TestCase):
    source_dir = None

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
        cohorts = json.loads((PINS / "sources.json").read_bytes())
        self.assertEqual(list(cohorts), ["uci-parkinsons-replicated", "uci-anuran-calls"])
        for dataset, entry in cohorts.items():
            with self.subTest(dataset=dataset):
                manifest = (PINS / entry["manifest"]).read_bytes()
                self.assertEqual(sha(manifest), entry["manifest_sha256"])
                pin = json.loads(manifest)
                split, frozen, features, labels, groups = replay_assignment(
                    PINS, self.source_dir / entry["download_filename"], dataset, pin)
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
