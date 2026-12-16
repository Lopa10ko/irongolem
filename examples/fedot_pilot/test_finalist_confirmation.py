import argparse
import sys
import tempfile
import unittest
from copy import deepcopy
from math import nextafter
from pathlib import Path

from cv_data import QUALITY_GATE_MODE
from finalist_confirmation import (
    confirmation_metrics, confirmation_result, fold_order, quality_gate_decisions, shortlist, verify_confirmation_shortlist,
)
from timed import sha, write_json


class ConfirmationTests(unittest.TestCase):
    def test_blocked_worker_rejects_changed_sibling_and_redirected_reserve(self):
        from cv_data import BLOCKED_PROMOTIONS_DATASETS, BLOCKED_PROMOTIONS_MODE

        dataset = BLOCKED_PROMOTIONS_DATASETS[0]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            reserve = root / "reserve"
            reserve.mkdir()
            (reserve / dataset).mkdir()
            identity = {"dataset": dataset, "trial": 1, "arm": "shared", "shared_sha256": "a" * 64}
            candidates = [{"graph_id": "starter"}]
            phase = {"policy_sha256": "policy", "shortlists": {}}
            for name in BLOCKED_PROMOTIONS_DATASETS:
                for trial in range(1, 11):
                    target = root / name / "shortlists" / f"{trial:02d}" / "shortlist.json"
                    target.parent.mkdir(parents=True)
                    write_json(target, {"identity": identity | {"dataset": name, "trial": trial}, "candidates": candidates})
                    phase["shortlists"][f"{name}/{trial}"] = sha(target.read_bytes())
            short = root / dataset / "shortlists/01/shortlist.json"
            manifest = {"dataset_id": dataset, "suite_profile": BLOCKED_PROMOTIONS_MODE,
                        "policy_sha256": "policy", "reserve_root": str(reserve)}
            inputs = {"identity": identity, "candidates": candidates, "reserve_root": str(reserve),
                      "phase": {"path": str(root / "shortlists.json")},
                      "shortlist": {"path": str(short), "sha256": sha(short.read_bytes())}}
            verify_confirmation_shortlist(inputs, phase, manifest)
            bundle = reserve / dataset / "confirmation.npz"
            bundle.symlink_to(root / "test-features.npz")
            with self.assertRaisesRegex(ValueError, "Reserve path differs"):
                verify_confirmation_shortlist(inputs, phase, manifest)
            bundle.unlink()
            target.write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "Changed benchmark record"):
                verify_confirmation_shortlist(inputs, phase, manifest)

    def test_substitute_best_distinct_below_margin_vector_even_outside_top_ten(self):
        from finalist_confirmation import shortlist_evidence

        starter = {"id": 0, "graph_id": "starter", "fitness": -.7}

        def candidate(index, fitness, graph_id=None):
            return {"id": index, "graph_id": graph_id or f"g{index}", "fitness": fitness,
                    "folds": [{"labels": [int(bit) for bit in f"{index:05b}"]}]}

        runs = [{"timed": {"valid": True}, "evaluations": [candidate(i, -.69) for i in range(1, 11)]}]
        arm = "blocked_promotions"

        def replay():
            return shortlist_evidence(runs, starter, [0]*5, range(5), arm=arm)

        self.assertEqual(replay()["substitution"]["reason"], "no_eligible_replacement")
        below = nextafter(-.69, 0)
        runs[0]["evaluations"].extend([candidate(11, below, "starter"), candidate(12, below),
                                       candidate(13, below), candidate(14, -.68)])
        result = replay()
        original = result["original_candidates"]
        self.assertEqual(original, shortlist(runs, starter, [0]*5, range(5), arm="diversity"))
        self.assertEqual(result["candidates"][:3], original[:3])
        self.assertEqual(result["candidates"][-1]["graph_id"], "g12")
        self.assertEqual(result["candidates"][-1]["cv_rank"], 12)
        self.assertEqual(result["substitution"]["displaced"], original[-1]["graph_id"])
        runs[0]["evaluations"] = [candidate(i, -.69 if i < 3 else below) for i in range(1, 4)]
        result = replay()
        self.assertEqual(result["substitution"]["reason"], "existing_below_margin")
        self.assertEqual(result["candidates"], result["original_candidates"])
        runs[0]["evaluations"].pop()
        self.assertEqual(replay()["substitution"]["reason"], "short_pool")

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
        candidates = [{"graph_id": "starter", "fitness": -.9}]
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
        gate = quality_gate_decisions({"candidates": candidates}, result | {"valid_timing": True})
        self.assertEqual(gate["cv-gated"]["winner"], {"graph_id": "previous"})
        self.assertEqual(gate["cv-gated"], gate["reserve-only"])
        self.assertTrue(gate["fallback"])

    def test_confirmation_metrics_exclude_failed_and_count_identical_reserve_vectors_once(self):
        short = {"candidates": [{"graph_id": f"g{i}", "cv_disagreements": [i]*i} for i in range(4)]}
        outcome = {"outcomes": [{"fitness": -.5, "labels": [0, 0]}, {"fitness": -.5, "labels": [0, 0]},
                                 {"error": {"stage": "confirmation"}}, {"fitness": -.8, "labels": [0, 1]}]}
        self.assertEqual(confirmation_metrics(short, outcome, 4), {
            "shortlist_graphs": ["g0", "g1", "g2", "g3"],
            "cv_disagreements": [.25, .5, .5, .75, .75, .75],
            "reserve_disagreements": [0., .5, .5], "distinct_predictions": 2,
        })

    def gate_fixture(self, cv_scores, reserve_scores, *, provisional=None):
        candidates = [{"graph_id": f"g{index}", "fitness": -cv} for index, cv in enumerate(cv_scores)]
        events = [{"kind": "reserve", "at_ns": 1, "opened_unix_ns": 0, "targets": [0], "score_rows": [0]}]
        for index, reserve in enumerate(reserve_scores):
            events.append({"kind": "admit", "at_ns": 2 + 5*index, "id": index})
            if reserve is None:
                break
            result = {"id": index, "fitness": -reserve} if reserve != "failed" else {
                "id": index, "error": {"stage": "confirmation", "message": "fixture"}}
            events.extend([
                {"kind": "fit_end", "at_ns": 3 + 5*index, "id": index,
                 "root_fit_invoked": True, "node_fits": 1},
                {"kind": "payload", "at_ns": 4 + 5*index, "id": index, "result": result},
                {"kind": "outcome", "at_ns": 5 + 5*index, "id": index, "payload_seq": len(events) + 1},
            ])
        outcome = confirmation_result(events, candidates, provisional, 0, 100, 100)
        return {"candidates": candidates}, outcome | {"valid_timing": True}

    def test_quality_gate_keeps_exact_decimal_boundary_and_next_eligible_in_cv_order(self):
        short, outcome = self.gate_fixture([.8, .79, .79, nextafter(.79, 0.)], [.7, .8, .8, .9])
        unchanged = deepcopy((short, outcome))
        gate = quality_gate_decisions(short, outcome)
        self.assertEqual((short, outcome), unchanged)
        self.assertEqual(gate["reserve-only"]["winner"]["graph_id"], "g3")
        self.assertEqual(gate["cv-gated"]["winner"]["graph_id"], "g1")
        self.assertEqual([row["passes_cv_margin"] for row in gate["candidates"]], [True, True, False])
        self.assertEqual(gate["candidates"][0]["cv_f1_delta"], -.010)
        self.assertLess(gate["candidates"][2]["cv_f1_delta"], -.010)
        self.assertTrue(gate["blocked"])

    def test_quality_gate_requires_strict_reserve_improvement_and_ignores_failed_or_incomplete_scores(self):
        short, outcome = self.gate_fixture([.8, .81, .81, .8], [.7, .7, "failed", None])
        gate = quality_gate_decisions(short, outcome)
        self.assertEqual(gate["cv-gated"]["winner"], gate["reserve-only"]["winner"])
        self.assertEqual(gate["cv-gated"]["winner"]["graph_id"], "g0")
        self.assertEqual([row["reserve_f1_delta"] for row in gate["candidates"]], [0., None, None])
        self.assertFalse(any(row["eligible"] for row in gate["candidates"]))
        self.assertEqual(outcome["counts"]["failed"], 1)
        self.assertEqual(outcome["counts"]["incomplete"], 1)

    def test_quality_gate_falls_back_identically_when_starter_fails_or_timing_is_invalid(self):
        short, outcome = self.gate_fixture([.8, .81], ["failed", .9])
        gate = quality_gate_decisions(short, outcome)
        self.assertEqual(gate["cv-gated"], gate["reserve-only"])
        self.assertIsNone(gate["cv-gated"]["winner"])
        self.assertEqual(gate["cv-gated"]["reason"], "shared_unavailable")
        self.assertFalse(gate["candidates"][0]["eligible"])
        provisional = {"graph_id": "cv-winner"}
        invalid = outcome | {"winner": provisional, "valid_timing": False}
        gate = quality_gate_decisions(short, invalid)
        self.assertEqual(gate["cv-gated"], gate["reserve-only"])
        self.assertEqual(gate["cv-gated"]["winner"], provisional)
        self.assertFalse(gate["changed"])

    def test_quality_gate_rejects_changed_margin_or_missing_score_provenance(self):
        short, outcome = self.gate_fixture([.8, .81], [.7, .9])
        for altered in (.01, "0.01", "0.011"):
            with self.subTest(altered=altered), self.assertRaisesRegex(ValueError, "pinned 0.010"):
                quality_gate_decisions(short, outcome, margin=altered)
        del short["candidates"][1]["fitness"]
        with self.assertRaisesRegex(ValueError, "CV score provenance"):
            quality_gate_decisions(short, outcome)

    def test_shared_confirmation_checks_receipt_key_identity_and_candidates(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "shortlist.json"
            candidates = [{"graph_id": "starter"}]
            identity = {"dataset": "example", "trial": 1, "arm": "shared", "shared_sha256": "a"*64}
            write_json(path, {"identity": identity, "candidates": candidates})
            digest = sha(path.read_bytes())
            bound = {"path": str(path), "sha256": digest}
            inputs = {"identity": identity, "shortlist": bound, "candidates": candidates}
            manifest = {"suite_profile": QUALITY_GATE_MODE, "dataset_id": "example"}
            phase = {"shortlists": {"example/1": digest}}
            verify_confirmation_shortlist(inputs, phase, manifest)
            for other_phase in (None, {"shortlists": {"example/1/shared": digest}}):
                with self.assertRaises(ValueError):
                    verify_confirmation_shortlist(inputs, other_phase, manifest)
            for change in ({"identity": identity | {"arm": "diversity"}}, {"candidates": []}):
                with self.assertRaises(ValueError):
                    verify_confirmation_shortlist(inputs | change, phase, manifest)
            path.write_text("{}")
            with self.assertRaisesRegex(ValueError, "Changed benchmark record"):
                verify_confirmation_shortlist(inputs, phase, manifest)


def rehearse(args):
    import numpy as np
    from sklearn import __version__

    from cv_data import BLOCKED_PROMOTIONS_DATASETS, BLOCKED_PROMOTIONS_MODE, DIVERSITY_MODE, GATED_MODES, finalist_mode, load_pins
    from finalist_confirmation import ALLOWANCE_NS, confirmation_record, run_stage, shortlist_from_inputs, shortlist_record
    from frozen_data import FrozenSplit, digest, json_bytes, write_sealed_split
    from graph_catalogue import build_catalogue

    root = args.output.resolve()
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
        mode = finalist_mode(dataset)
        arm = "diversity" if mode in (DIVERSITY_MODE, *GATED_MODES) else None
        if mode == BLOCKED_PROMOTIONS_MODE:
            arm = mode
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
            metadata["suite_profile"] = mode
        if mode == BLOCKED_PROMOTIONS_MODE:
            metadata.update(reserve_root=str(reserve), policy_sha256="synthetic-rehearsal")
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
        expected = shortlist_from_inputs(inputs)
        short = shortlist_record(folder / "shortlist", expected)
        assert len(short["candidates"]) == 4 and short["remaining_ns"] > 0, short
        inputs = {"candidates": short["candidates"], "reserve_root": str(reserve),
                  "split": str(split.path), "split_sha256": split.manifest["frozen_split_sha256"],
                  "catalogue": str(catalogue_path), "catalogue_sha256": digest(catalogue_path),
                  "fedot_root": str(args.fedot_root), "golem_root": str(args.golem_root)}
        if arm:
            identity = {"dataset": dataset, "trial": 1, "arm": "shared" if mode in GATED_MODES else arm,
                        "shared_sha256": windows[0]["sha256"]}
            key = f"{dataset}/1" if mode in GATED_MODES else f"{dataset}/1/{arm}"
            result_path, phase_path = folder / "shortlist.json", folder / "shortlists.json"
            if mode == BLOCKED_PROMOTIONS_MODE:
                paths = {}
                for cohort in BLOCKED_PROMOTIONS_DATASETS:
                    for trial in range(1, 11):
                        path = folder / cohort / "shortlists" / f"{trial:02d}" / "shortlist.json"
                        path.parent.mkdir(parents=True)
                        write_json(path, short | {"identity": identity | {"dataset": cohort, "trial": trial}})
                        paths[f"{cohort}/{trial}"] = path
                result_path = paths[key]
            else:
                write_json(result_path, short | {"identity": identity})
                paths = {key: result_path}
            receipt = {"shortlists": {name: digest(path) for name, path in paths.items()}}
            if mode == BLOCKED_PROMOTIONS_MODE:
                receipt["policy_sha256"] = metadata["policy_sha256"]
            write_json(phase_path, receipt)
            inputs.update(identity=identity, shortlist={"path": str(result_path), "sha256": receipt["shortlists"][key]},
                          phase={"path": str(phase_path), "sha256": digest(phase_path)})
        run_stage(folder / "confirmation", "confirmation", inputs, short["remaining_ns"])
        actual = confirmation_record(short, folder / "confirmation", shared, split.manifest)
        write_json(folder / "terminal.json", actual)
        assert actual["valid_timing"] and actual["counts"]["successful"] == 4, actual
        if mode in GATED_MODES:
            decisions = quality_gate_decisions(short, actual)
            assert all(decisions[rule]["winner"] is not None for rule in ("reserve-only", "cv-gated")), decisions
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
