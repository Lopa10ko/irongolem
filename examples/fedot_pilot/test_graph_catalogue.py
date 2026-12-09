import argparse
import os
import sys
import tempfile
import unittest
from collections import Counter, deque
from pathlib import Path

from baseline import opt_graph
from evaluator import GOLEM_REVISION, verify_checkout, verify_import
from graph_catalogue import EDIT_FAMILIES, build_catalogue, canonical_id, compact_json, load_catalogue


def graph(names, edges):
    return {"nodes": [{"name": name, "params": {}} for name in names], "edges": edges}


class CatalogueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalogue = build_catalogue()

    def test_graph_counts_reachability_and_sorted_edits(self):
        catalogue = self.catalogue
        graphs, neighbors, starters = (catalogue[key] for key in ("graphs", "neighbors", "starters"))
        self.assertEqual(len(graphs), 1110)
        self.assertEqual(starters, [canonical_id(record) for record in (
            graph(("scaling", "logit"), [[0, 1]]),
            graph(("scaling", "knn"), [[0, 1]]),
            graph(("normalization", "logit"), [[0, 1]]),
            graph(("normalization", "knn"), [[0, 1]]),
            graph(("scaling", "poly_features", "logit"), [[0, 1], [1, 2]]),
            graph(("scaling", "knn", "normalization"), [[0, 1], [2, 1]]),
        )])
        self.assertEqual(graphs.keys(), neighbors.keys())
        shapes = Counter()
        directed_edits = Counter()
        for parent, families in neighbors.items():
            record = graphs[parent]
            self.assertEqual(canonical_id(record), parent)
            root_arity = sum(child == 0 for _, child in record["edges"])
            shared = len(record["edges"]) >= len(record["nodes"])
            shapes[(root_arity, shared)] += 1
            self.assertEqual(families.keys(), set(EDIT_FAMILIES))
            self.assertTrue(any(families.values()))
            for family, ids in families.items():
                directed_edits[family] += len(ids)
                self.assertEqual(ids, sorted(set(ids)))
                self.assertNotIn(parent, ids)
                self.assertLessEqual(set(ids), graphs.keys())
        self.assertEqual(shapes, {(1, False): 128, (2, False): 290, (2, True): 692})
        self.assertEqual(directed_edits, {"replacement": 6298, "insertion": 2140, "removal": 3240, "branch": 2940})
        visited, pending = set(starters), deque(starters)
        while pending:
            for destinations in neighbors[pending.popleft()].values():
                for destination in destinations:
                    if destination not in visited:
                        visited.add(destination)
                        pending.append(destination)
        self.assertEqual(visited, graphs.keys())

    def test_ids_preserve_parameters_and_shared_ancestors_under_renumbering(self):
        shared = graph(("scaling", "normalization", "poly_features", "logit"),
                       [[0, 1], [0, 2], [1, 3], [2, 3]])
        permuted = graph(("logit", "poly_features", "scaling", "normalization"),
                         [[1, 0], [3, 0], [2, 1], [2, 3]])
        copied = graph(("scaling", "normalization", "poly_features", "logit", "scaling"),
                       [[0, 1], [4, 2], [1, 3], [2, 3]])
        self.assertEqual(canonical_id(shared), canonical_id(permuted))
        self.assertNotEqual(canonical_id(shared), canonical_id(copied))
        self.assertIn(canonical_id(shared), self.catalogue["graphs"])
        self.assertIn(canonical_id(copied), self.catalogue["graphs"])
        permuted["nodes"][0]["params"] = {"C": 1.5}
        self.assertNotEqual(canonical_id(shared), canonical_id(permuted))

    def test_deterministic_serialization_and_load_validation(self):
        generated = compact_json(self.catalogue)
        self.assertEqual(generated, compact_json(build_catalogue()))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "graph-catalogue.json"
            path.write_text(generated + "\n", encoding="utf-8")
            self.assertEqual(load_catalogue(path), self.catalogue)
            first, second = self.catalogue["starters"][:2]
            path.write_text(generated.replace(f'"starters":["{first}","{second}"',
                                               f'"starters":["{second}","{first}"'), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Invalid branching graph catalogue"):
                load_catalogue(path)

    def test_every_edit_changes_the_graph_under_pinned_golem_equality(self):
        graphs = {graph_id: opt_graph(record) for graph_id, record in self.catalogue["graphs"].items()}
        for parent, families in self.catalogue["neighbors"].items():
            for family, ids in families.items():
                for destination in ids:
                    self.assertNotEqual(graphs[parent], graphs[destination], (parent, family, destination))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--golem-root", type=Path, required=True)
    args = parser.parse_args()
    verify_checkout(args.golem_root, GOLEM_REVISION)
    sys.path.insert(0, str(args.golem_root.resolve()))
    with tempfile.TemporaryDirectory(prefix="fedot-catalogue-check-") as directory:
        os.environ["MPLCONFIGDIR"] = directory
        verify_import("golem", args.golem_root)
        unittest.main(argv=[sys.argv[0]])
