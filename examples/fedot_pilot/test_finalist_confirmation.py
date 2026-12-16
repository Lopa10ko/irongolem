import argparse
import sys
import unittest
from pathlib import Path

from finalist_confirmation import confirmation_metrics, confirmation_result, fold_order, shortlist


class ConfirmationTests(unittest.TestCase):
    def test_diversity_ranks_vectors_inside_the_first_ten_then_restores_cv_order(self):
        def evaluation(index, labels, fitness=None):
            return {"id": index, "graph_id": f"g{index}", "fitness": -.9 + .01*index if fitness is None else fitness,
                    "folds": [{"labels": list(map(int, labels))}]}

        patterns = ["100000", "010000", "001000", "000100", "000010", "000001", "110000",
                    "111100", "001111", "110011", "011111"]
        starter = {"id": 0, "graph_id": "starter", "fitness": -.2}
        runs = [{"timed": {"valid": True}, "evaluations": [evaluation(i, pattern) for i, pattern in enumerate(patterns, 1)]},
                {"timed": {"valid": True}, "evaluations": [evaluation(0, patterns[0], -.89),
                                                               evaluation(1, "000000", -.2)]},
                {"timed": {"valid": False}, "evaluations": [evaluation(0, "111111", -1.)]}]
        existing = shortlist(runs, starter, [0]*6, range(6), arm="existing")
        diverse = shortlist(runs, starter, [0]*6, range(6), arm="diversity")
        self.assertEqual([row["graph_id"] for row in existing], ["starter", "g1", "g2", "g3"])
        self.assertEqual([row["graph_id"] for row in diverse], ["starter", "g1", "g8", "g9"])
        self.assertEqual([row["cv_rank"] for row in diverse], [0, 1, 8, 9])
        self.assertEqual([row["cv_disagreements"] for row in diverse], [[], [1], [4, 3], [4, 5, 4]])
        self.assertEqual(diverse[1]["restart"], 1)

    def test_diversity_allows_an_empty_or_short_candidate_pool(self):
        starter = {"id": 0, "graph_id": "starter", "fitness": -.2}
        row = {"id": 1, "graph_id": "other", "fitness": -.1, "folds": [{"labels": [1, 0]}]}
        self.assertEqual(len(shortlist([], starter, [0, 0], range(2), arm="diversity")), 1)
        runs = [{"timed": {"valid": True}, "evaluations": [row]}]
        self.assertEqual([candidate["graph_id"] for candidate in shortlist(
            runs, starter, [0, 0], range(2), arm="diversity")], ["starter", "other"])

    def test_prediction_deduplication_and_cross_restart_ties(self):
        def evaluation(index, graph, fitness, labels):
            return {"id": index, "graph_id": graph, "fitness": fitness,
                    "folds": [{"labels": labels[:2]}, {"labels": labels[2:]}]}

        starter = {"id": 0, "graph_id": "starter", "fitness": -.2}
        runs = [
            {"timed": {"valid": True}, "evaluations": [
                evaluation(0, "starter-like", -.2, [0, 0, 0, 0]),
                evaluation(1, "first", -.8, [1, 1, 0, 0]),
                evaluation(2, "middle", -.7, [1, 0, 0, 0])]},
            {"timed": {"valid": True}, "evaluations": [
                evaluation(0, "same", -.8, [1, 1, 0, 0]),
                evaluation(1, "last", -.6, [0, 0, 1, 0]),
                evaluation(2, "excluded", -.55, [0, 0, 0, 1])]},
        ]
        selected = shortlist(runs, starter, [0]*4, fold_order([[1, 3], [0, 2]]))
        self.assertEqual([r["graph_id"] for r in selected], ["starter", "first", "middle", "last"])
        self.assertEqual(selected[1]["restart"], 1)

    def test_exact_cutoff_tie_prefers_starter(self):
        candidates = [{"graph_id": name} for name in ("starter", "tied")]
        inputs = {"opened_unix_ns": 20, "targets": [0, 1], "score_rows": [3, 4]}
        events = [{"kind": "reserve", "at_ns": 2, **inputs}]
        for i, end in enumerate((7, 10)):
            events.extend([
                {"kind": "admit", "at_ns": 4+3*i, "id": i},
                {"kind": "fit_end", "at_ns": 5+3*i, "id": i,
                 "root_fit_invoked": True, "node_fits": 2},
                {"kind": "payload", "at_ns": end-1, "id": i, "result":
                 {"id": i, "fitness": -1., "labels": [0, 1]}},
                {"kind": "outcome", "at_ns": end, "id": i, "payload_seq": len(events)+2},
            ])
        result = confirmation_result(events, candidates, None, 1, 10, 11)
        self.assertEqual(result["winner"]["graph_id"], "starter")
        self.assertEqual(result["counts"]["successful"], 2)
        self.assertEqual(result["counts"]["root_fit_invocations"], 2)

    def test_late_starter_uses_cv_fallback(self):
        candidates = [{"graph_id": "starter"}]
        events = [
            {"kind": "reserve", "at_ns": 3, "opened_unix_ns": 20, "targets": [0], "score_rows": [3]},
            {"kind": "admit", "at_ns": 9, "id": 0},
            {"kind": "payload", "at_ns": 10, "id": 0, "result": {"id": 0, "fitness": -1., "labels": [0]}},
            {"kind": "outcome", "at_ns": 11, "id": 0, "payload_seq": 2},
        ]
        result = confirmation_result(events, candidates, {"graph_id": "previous"}, 1, 10, 12)
        self.assertEqual(result["winner"], {"graph_id": "previous"})
        self.assertEqual(result["counts"]["late"], 1)
        self.assertTrue(result["counts"]["fallback"])

    def test_confirmation_metrics_exclude_failed_and_count_identical_reserve_vectors_once(self):
        short = {"candidates": [{"graph_id": f"g{i}", "cv_disagreements": [i]*i} for i in range(4)]}
        outcome = {"outcomes": [{"fitness": -.5, "labels": [0, 0]}, {"fitness": -.5, "labels": [0, 0]},
                                 {"error": {"stage": "confirmation"}}, {"fitness": -.8, "labels": [0, 1]}]}
        self.assertEqual(confirmation_metrics(short, outcome, 4), {
            "shortlist_graphs": ["g0", "g1", "g2", "g3"],
            "cv_disagreements": [.25, .5, .5, .75, .75, .75],
            "reserve_disagreements": [0., .5, .5], "distinct_predictions": 2,
        })


def rehearse(args):
    import numpy as np
    from sklearn import __version__

    from cv_data import DIVERSITY_DATASETS, DIVERSITY_MODE, load_pins
    from finalist_confirmation import ALLOWANCE_NS, confirmation_record, run_stage, shortlist_record
    from frozen_data import FrozenSplit, digest, json_bytes, write_sealed_split
    from graph_catalogue import build_catalogue
    from timed import write_json

    root = args.output
    catalogue = build_catalogue()
    catalogue_path = root / "graph-catalogue.json"
    catalogue_path.write_bytes(json_bytes(catalogue) + b"\n")
    starter = catalogue["starters"][4]
    large = [gid for gid, graph in catalogue["graphs"].items() if len(graph["nodes"]) == 6]
    logit = next(gid for gid in large if catalogue["graphs"][gid]["nodes"][0]["name"] == "logit")
    knn = next(gid for gid in large if catalogue["graphs"][gid]["nodes"][0]["name"] == "knn")
    branch = next(gid for gid in large if gid not in (logit, knn) and len(catalogue["graphs"][gid]["edges"]) > 5)
    rng = np.random.default_rng(3391)
    reserve = root / "rehearsal-reserve"
    for dataset, pin in load_pins(args.pins).items():
        folder = root / dataset
        arm = "diversity" if dataset in DIVERSITY_DATASETS else None
        train, reserved = (pin["partition_sizes"][key] for key in ("search", "confirmation"))
        width = (pin["encoding"] if arm else pin)["encoded_predictors"]
        classes = len(pin["class_map"])
        n = train + reserved + classes
        targets = np.arange(n) % classes
        x = rng.normal(size=(n, width))
        x[:, 0] += targets / classes
        fit, validation = list(range(train)), list(range(train, train+reserved))
        metadata = {"dataset_id": dataset, "n_rows": n, "n_features": width, "n_classes": classes,
                    "scikit_learn": __version__}
        if arm:
            metadata["suite_profile"] = DIVERSITY_MODE
        split_path = write_sealed_split(folder, x, targets, {
            "development": fit, "confirmation": validation, "test": list(range(train+reserved, n)),
        }, metadata, reserve=reserve / dataset, holdout=root / "rehearsal-test" / dataset)
        split = FrozenSplit(split_path)
        shared = {"id": 0, "graph_id": starter, "fitness": -.1}
        rows = [targets[:train].copy() for _ in range(4)]
        for index, vector in enumerate(rows):
            vector[:index] = (vector[:index]+1) % classes
        rows = [vector.tolist() for vector in rows]
        scored = [{"id": i+1, "graph_id": gid, "fitness": -(4-i)/10,
                   "folds": [{"labels": v}]} for i, (gid, v) in enumerate(zip((logit, knn, branch), rows[1:]))]
        windows = []
        for i in range(5):
            path = folder / f"fixture-{i}.json"
            write_json(path, {"timed": {"valid": True}, "evaluations": scored})
            windows.append({"path": str(path), "sha256": digest(path)})
        inputs = {"windows": windows, "starter": shared, "starter_vector": rows[0], "order": fit}
        if arm:
            inputs["arm"] = arm
        run_stage(folder / "shortlist", "shortlist", inputs, ALLOWANCE_NS)
        expected = shortlist([{"timed": {"valid": True}, "evaluations": scored}], shared, rows[0], fit, arm=arm)
        short = shortlist_record(folder / "shortlist", expected)
        assert len(short["candidates"]) == 4 and short["remaining_ns"] > 0, short
        inputs = {"candidates": short["candidates"], "reserve_root": str(reserve),
                  "split": str(split.path), "split_sha256": split.manifest["frozen_split_sha256"],
                  "catalogue": str(catalogue_path), "catalogue_sha256": digest(catalogue_path),
                  "fedot_root": str(args.fedot_root), "golem_root": str(args.golem_root)}
        if arm:
            identity = {"dataset": dataset, "trial": 1, "arm": arm, "shared_sha256": windows[0]["sha256"]}
            result_path, phase_path = folder / "shortlist.json", folder / "shortlists.json"
            write_json(result_path, short | {"identity": identity})
            write_json(phase_path, {"shortlists": {f"{dataset}/1/{arm}": digest(result_path)}})
            inputs.update(identity=identity, shortlist={"path": str(result_path), "sha256": digest(result_path)},
                          phase={"path": str(phase_path), "sha256": digest(phase_path)})
        run_stage(folder / "confirmation", "confirmation", inputs, short["remaining_ns"])
        actual = confirmation_record(short, folder / "confirmation", shared, split.manifest)
        write_json(folder / "terminal.json", actual)
        assert actual["valid_timing"] and actual["counts"]["successful"] == 4, actual
        charged = short["charged_ns"] + actual["timing"]["trigger_ns"] - actual["timing"]["origin_ns"]
        print(dataset, "cold confirmation for four finalists passed", charged, "ns", flush=True)
    blocked = root / "blocked-confirmation"
    command = [sys.executable, "-B", "-c", "import time; time.sleep(120)"]
    run_stage(blocked, "confirmation", {}, ALLOWANCE_NS, command=command)
    actual = confirmation_record({"candidates": [shared], "remaining_ns": ALLOWANCE_NS, "valid_timing": True},
                                 blocked, shared, split.manifest)
    write_json(blocked / "terminal.json", actual)
    assert actual["reason"] == "deadline" and actual["valid_timing"] and actual["counts"]["fallback"], actual
    print("blocked confirmation cutoff and fallback passed", actual["timing"]["cleanup_ns"], "ns", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rehearse", action="store_true")
    parser.add_argument("--pins", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--fedot-root", type=Path)
    parser.add_argument("--golem-root", type=Path)
    args, remaining = parser.parse_known_args()
    if args.rehearse:
        rehearse(args)
    else:
        unittest.main(argv=[__file__, *remaining])
