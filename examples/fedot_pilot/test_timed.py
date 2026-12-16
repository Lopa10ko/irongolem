import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from timed import (Journal, checkpoint, finalist_driver_window, finalist_window, group_alive, read_events,
                   replay as replay_journal, supervise)

ORIGIN = 100
DEADLINE = 60_000_000_100


def event(kind, at_ns, **fields):
    return {"kind": kind, "at_ns": at_ns, **fields}


def admit(individual, graph, at_ns, parent=None, generation=0):
    return event("admit", at_ns, id=individual, graph_id=graph, parent_id=parent,
                 edit="replacement" if parent is not None else None, generation=generation)


def outcome(individual, at_ns, score, label=0):
    folds = [{"fold": i, "status": "scored", "root_fit_invoked": True,
              "node_fits": 2, "labels": [label]} for i in range(5)]
    return event("outcome", at_ns, id=individual,
                 result={"id": individual, "fitness": -score, "folds": folds})


def replay(driver_events, *args):
    staged = []
    for row in driver_events:
        if row["kind"] == "outcome" and "result" in row:
            staged.append(event("payload", row["at_ns"], id=row["id"], result=row["result"]))
            row = event("outcome", row["at_ns"], id=row["id"], payload_seq=len(staged) - 1)
        staged.append(row)
    return replay_journal(staged, *args)


class ReplayTests(unittest.TestCase):
    def setUp(self):
        graph = {"nodes": [], "edges": []}
        self.catalogue = {"graphs": {"a": graph, "b": graph}, "starters": ["a", "b"],
                          "neighbors": {"a": {"replacement": ["b"]}, "b": {"replacement": ["a"]}}}

    def test_exact_boundary_tie_repeat_and_late_higher_score(self):
        records = [event("ready", 100, manifest={}), admit(0, "a", 150), outcome(0, 200, 0.4),
                   admit(1, "b", 300), outcome(1, 350, 0.4),
                   admit(2, "a", 450, 1, 1), admit(3, "b", 451, 0, 1),
                   outcome(2, DEADLINE, 0.6, 1), outcome(3, DEADLINE + 1, 0.9, 2)]
        output = replay(records, [], self.catalogue, "golem", ORIGIN, DEADLINE)
        self.assertEqual(output["winner"]["id"], 2)
        self.assertEqual(output["counts"]["attempted"], 4)
        self.assertEqual(output["counts"]["successful"], 3)
        self.assertEqual(output["counts"]["distinct_graphs"], 2)
        self.assertEqual(output["counts"]["late"], 1)
        self.assertEqual(checkpoint(output["evaluations"], DEADLINE - 1)["best_f1"], 0.4)
        self.assertEqual(checkpoint(output["evaluations"], DEADLINE)["distinct_predictions"], 2)

    def test_admission_at_cutoff_and_partial_fit(self):
        rows = [event("ready", 100, manifest={}), admit(0, "a", 110), admit(1, "b", DEADLINE)]
        worker = [event("fold_start", 120, id=0, fold=0),
                  event("fold_end", 150, id=0, fold=0, root_fit_invoked=True, node_fits=2),
                  event("fold_start", 155, id=0, fold=1)]
        output = replay(rows, worker, self.catalogue, "rust", ORIGIN, DEADLINE)
        self.assertEqual(output["winner"], None)
        self.assertEqual(output["counts"]["root_fit_invocations"], 1)
        self.assertEqual(output["counts"]["unknown_root_fits"], 1)
        self.assertEqual(output["counts"]["incomplete"], 1)
        self.assertTrue(output["violations"])

    def test_startup_uses_budget_and_early_zero_is_recoverable(self):
        output = replay([], [], self.catalogue, "rust", ORIGIN, DEADLINE)
        self.assertEqual(output["counts"]["successful"], 0)
        self.assertIsNone(output["winner"])
        self.assertIsNone(output["manifest"])

    def test_staged_result_without_commit_remains_incomplete(self):
        rows = [event("ready", 100, manifest={}), admit(0, "a", 110), outcome(0, 150, 0.4),
                admit(1, "b", 160), event("payload", 200, id=1, result=outcome(1, 200, 0.9)["result"])]
        output = replay(rows, [], self.catalogue, "rust", ORIGIN, DEADLINE)
        self.assertEqual(output["winner"]["id"], 0)
        self.assertEqual(output["counts"]["incomplete"], 1)

    def test_earliest_submitted_exact_best(self):
        rows = [event("ready", 100, manifest={}), admit(0, "a", 110), admit(1, "b", 111),
                outcome(1, 130, 0.4), outcome(0, 140, 0.4)]
        output = replay(rows, [], self.catalogue, "rust", ORIGIN, DEADLINE)
        self.assertEqual(output["winner"]["id"], 0)

    def test_more_than_sixty_evaluations_and_nine_generations(self):
        graphs = {str(i): {"nodes": [], "edges": []} for i in range(67)}
        catalogue = {"graphs": graphs, "starters": ["0"],
                     "neighbors": {str(i): {"replacement": [str(i + 1)]} for i in range(66)}}
        rows = [event("ready", 100, manifest={})]
        for i in range(67):
            rows.extend([admit(i, str(i), 101 + i * 2, i - 1 if i else None, i),
                         outcome(i, 102 + i * 2, i / 100)])
        output = replay(rows, [], catalogue, "rust", ORIGIN, DEADLINE)
        self.assertEqual(output["counts"]["successful"], 67)
        self.assertEqual(output["winner"]["id"], 66)

    def test_90_second_window_preserves_its_60_second_checkpoint(self):
        final = ORIGIN + 90_000_000_000
        rows = [event("ready", ORIGIN, manifest={}), admit(0, "a", ORIGIN + 1),
                outcome(0, DEADLINE, 0.4), admit(1, "b", DEADLINE + 1),
                outcome(1, final, 0.7), admit(2, "a", final, 1, 1)]
        output = replay(rows, [], self.catalogue, "rust", ORIGIN, final)
        self.assertEqual(checkpoint(output["evaluations"], DEADLINE)["best_f1"], 0.4)
        self.assertEqual(checkpoint(output["evaluations"], final)["best_f1"], 0.7)
        self.assertEqual(output["counts"]["attempted"], 2)
        self.assertTrue(output["violations"])

    def test_finalist_window_derives_seed_driver_and_budget(self):
        for arm in ("rust", "golem", "confirmation"):
            early = finalist_window("uci-cmc", arm, 10, 4)
            fifth = finalist_window("uci-cmc", arm, 10, 5)
            self.assertEqual((early["seed"], fifth["seed"]), (49, 50))
            self.assertEqual(early["time_budget_ns"], 60_000_000_000)
            self.assertEqual(fifth["time_budget_ns"], (60 if arm == "confirmation" else 90) * 10**9)
            self.assertEqual(fifth["driver"], "golem" if arm == "golem" else "rust")
        for invalid in (("unknown", "rust", 1, 1), ("uci-cmc", "unknown", 1, 1),
                        ("uci-cmc", "rust", 11, 1), ("uci-cmc", "rust", 1, 6),
                        ("uci-cmc", "rust", True, 1)):
            with self.assertRaises(ValueError):
                finalist_window(*invalid)

    def test_diversity_window_derives_driver_and_budget_without_extra_searches(self):
        for dataset in ("uci-emg-gestures", "uci-mice-protein-expression"):
            shared = finalist_window(dataset, "shared", 10, 5)
            self.assertEqual((shared["driver"], shared["seed"], shared["time_budget_ns"]),
                             ("rust", 50, 60_000_000_000))
            for arm in ("rust", "golem"):
                control = finalist_window(dataset, arm, 10, 5)
                self.assertEqual((control["driver"], control["seed"], control["time_budget_ns"]),
                                 (arm, 50, 90_000_000_000))
                self.assertEqual(finalist_window(dataset, arm, 10, 4)["time_budget_ns"], 60_000_000_000)
            for arm in ("confirmation", "existing", "diversity"):
                with self.assertRaises(ValueError):
                    finalist_window(dataset, arm, 10, 5)
        with self.assertRaises(ValueError):
            finalist_window("uci-cmc", "shared", 10, 5)

    def test_quality_gate_allows_exactly_the_shared_rust_schedule(self):
        from cv_data import BLOCKED_PROMOTIONS_DATASETS, QUALITY_GATE_DATASETS

        for dataset in QUALITY_GATE_DATASETS + BLOCKED_PROMOTIONS_DATASETS:
            for trial in range(1, 11):
                for restart in range(1, 6):
                    window = finalist_window(dataset, "shared", trial, restart)
                    self.assertEqual((window["driver"], window["seed"], window["time_budget_ns"]),
                                     ("rust", 5 * (trial - 1) + restart, 60_000_000_000))
            for arm in ("rust", "golem", "confirmation", "gated", "reserve-only"):
                with self.assertRaises(ValueError):
                    finalist_window(dataset, arm, 10, 5)
            for trial, restart in ((0, 1), (11, 1), (1, 0), (1, 6), (True, 1), (1, 1.0)):
                with self.assertRaises(ValueError):
                    finalist_window(dataset, "shared", trial, restart)


class JournalTests(unittest.TestCase):
    def test_driver_rejects_changed_finalist_identity_before_evaluation(self):
        window = finalist_window("uci-cmc", "golem", 10, 5)
        manifest = {"mode": "fixed_time", "suite_profile": "finalist_confirmation", "dataset_id": "uci-cmc",
                    "policy_sha256": "pinned"}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            journal = SimpleNamespace(path=path / "driver.jsonl", origin_ns=ORIGIN,
                                      deadline_ns=ORIGIN + window["time_budget_ns"])
            inputs = {"implementation": "golem", "window": window, "manifest": {"policy_sha256": "pinned"}}
            (path / "run-inputs.json").write_text(json.dumps(inputs))
            self.assertEqual(finalist_driver_window(journal, manifest, "golem", seed=50), window)
            for changed in (dict(manifest, dataset_id="uci-deterding-vowel"), dict(manifest, policy_sha256="changed"), {}):
                with self.assertRaises(ValueError):
                    finalist_driver_window(journal, changed, "golem", seed=50)
            with self.assertRaises(ValueError):
                finalist_driver_window(journal, manifest, "golem", seed=49)
            with self.assertRaises(ValueError):
                finalist_driver_window(journal, manifest, "rust", seed=50)
            journal.deadline_ns -= 1
            with self.assertRaises(ValueError):
                finalist_driver_window(journal, manifest, "golem", seed=50)

    def test_diversity_driver_rejects_another_profile_before_evaluation(self):
        window = finalist_window("uci-emg-gestures", "shared", 10, 5)
        manifest = {"mode": "fixed_time", "suite_profile": "diversity_shortlisting",
                    "dataset_id": "uci-emg-gestures", "policy_sha256": "pinned"}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            journal = SimpleNamespace(path=path / "driver.jsonl", origin_ns=ORIGIN,
                                      deadline_ns=ORIGIN + window["time_budget_ns"])
            inputs = {"implementation": "rust", "window": window,
                      "manifest": {"policy_sha256": "pinned"}}
            (path / "run-inputs.json").write_text(json.dumps(inputs))
            self.assertEqual(finalist_driver_window(journal, manifest, "rust", seed=50), window)
            for profile in ("finalist_confirmation", "fixed_time", None):
                with self.assertRaises(ValueError):
                    finalist_driver_window(journal, dict(manifest, suite_profile=profile), "rust", seed=50)
            with self.assertRaises(ValueError):
                finalist_driver_window(journal, manifest, "golem", seed=50)
            with self.assertRaises(ValueError):
                finalist_driver_window(journal, manifest, "rust", seed=49)
            journal.deadline_ns += 30_000_000_000
            with self.assertRaises(ValueError):
                finalist_driver_window(journal, manifest, "rust", seed=50)

    def test_diversity_source_index_checks_each_leaf(self):
        from cv_data import DIVERSITY_PIN_DIR, load_pins

        loaded = load_pins(DIVERSITY_PIN_DIR)
        self.assertEqual(loaded["uci-mice-protein-expression"]["download_filename"],
                         "uci-mice-protein-expression.csv")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            index = (DIVERSITY_PIN_DIR / "sources.json").read_bytes()
            (path / "sources.json").write_bytes(index)
            for entry in json.loads(index).values():
                pin = entry["manifest"]
                (path / pin).write_bytes((DIVERSITY_PIN_DIR / pin).read_bytes())
            (path / "uci-mice-protein-expression-source.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "CV source pin changed for uci-mice-protein-expression"):
                load_pins(path)

    def test_quality_gate_driver_checks_identity_and_grant_before_evaluation(self):
        from cv_data import QUALITY_GATE_DATASETS, QUALITY_GATE_MODE

        dataset, other_dataset = QUALITY_GATE_DATASETS
        window = finalist_window(dataset, "shared", 10, 5)
        manifest = {"mode": "fixed_time", "suite_profile": QUALITY_GATE_MODE,
                    "dataset_id": dataset, "policy_sha256": "pinned"}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            journal = SimpleNamespace(path=path / "driver.jsonl", origin_ns=ORIGIN,
                                      deadline_ns=ORIGIN + 60_000_000_000)
            inputs = {"implementation": "rust", "window": window, "manifest": manifest}
            inputs_path = path / "run-inputs.json"
            for changed in (dict(window, driver="golem"), dict(window, seed=49),
                            dict(window, time_budget_ns=90_000_000_000),
                            finalist_window(other_dataset, "shared", 10, 5)):
                inputs_path.write_text(json.dumps(dict(inputs, window=changed)))
                with self.assertRaises(ValueError):
                    finalist_driver_window(journal, manifest, "rust", seed=50)
            inputs_path.write_text(json.dumps(inputs))
            self.assertEqual(finalist_driver_window(journal, manifest, "rust", seed=50), window)
            with self.assertRaises(ValueError):
                finalist_driver_window(journal, dict(manifest, suite_profile="diversity_shortlisting"), "rust")
            with self.assertRaises(ValueError):
                finalist_driver_window(journal, manifest, "golem")
            journal.deadline_ns += 1
            with self.assertRaises(ValueError):
                finalist_driver_window(journal, manifest, "rust")

    def test_quality_gate_pins_exact_source_and_margin(self):
        from cv_data import (QUALITY_GATE_DATASETS, QUALITY_GATE_PIN_DIR, QUALITY_GATE_POLICY,
                             finalist_harness_sha256, load_pins, read_policy)

        pinned = load_pins(QUALITY_GATE_PIN_DIR)
        self.assertEqual(tuple(pinned), QUALITY_GATE_DATASETS)
        for dataset, pin in pinned.items():
            self.assertEqual(pin["download_filename"], f"{dataset}.zip")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            index = (QUALITY_GATE_PIN_DIR / "sources.json").read_bytes()
            (path / "sources.json").write_bytes(index)
            for entry in json.loads(index).values():
                pin = entry["manifest"]
                (path / pin).write_bytes((QUALITY_GATE_PIN_DIR / pin).read_bytes())
            (path / "uci-wisdm-watch-source.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "CV source pin changed for uci-wisdm-watch"):
                load_pins(path)
            (path / "sources.json").write_bytes(index + b"\n")
            with self.assertRaisesRegex(ValueError, "CV source pins changed"):
                load_pins(path)
            policy_path = path / "policy.json"
            policy = {**QUALITY_GATE_POLICY, "harness_sha256": finalist_harness_sha256(),
                      "rust_binary_sha256": "a" * 64}
            policy_path.write_text(json.dumps(policy))
            self.assertEqual(read_policy(path)[0]["cv_margin"], "0.010")
            for margin in ("0.01", "0.011", 0.010):
                policy_path.write_text(json.dumps(dict(policy, cv_margin=margin)))
                with self.assertRaisesRegex(ValueError, "benchmark policy differs"):
                    read_policy(path)

    def test_blocked_promotions_pins_and_driver_have_one_exact_budget(self):
        from cv_data import (
            BLOCKED_PROMOTIONS_DATASETS, BLOCKED_PROMOTIONS_PIN_DIR, BLOCKED_PROMOTIONS_POLICY,
            finalist_harness_sha256, load_pins, read_policy,
        )

        self.assertEqual(tuple(load_pins(BLOCKED_PROMOTIONS_PIN_DIR)), BLOCKED_PROMOTIONS_DATASETS)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            policy = BLOCKED_PROMOTIONS_POLICY | {
                "harness_sha256": finalist_harness_sha256(), "rust_binary_sha256": "a" * 64}
            target = root / "policy.json"
            target.write_text(json.dumps(policy))
            self.assertEqual(read_policy(root)[0]["cv_margin"], "0.010")
            for value in (0.01, "0.01", "0.011"):
                target.write_text(json.dumps(policy | {"cv_margin": value}))
                with self.assertRaisesRegex(ValueError, "policy differs"):
                    read_policy(root)
            dataset = BLOCKED_PROMOTIONS_DATASETS[0]
            window = finalist_window(dataset, "shared", 1, 1)
            manifest = {"mode": "fixed_time", "suite_profile": policy["mode"], "dataset_id": dataset,
                        "policy_sha256": "policy"}
            inputs = {"implementation": "rust", "window": window, "manifest": manifest}
            (root / "run-inputs.json").write_text(json.dumps(inputs))
            journal = SimpleNamespace(path=root / "driver.jsonl", origin_ns=ORIGIN,
                                      deadline_ns=ORIGIN + 60_000_000_000)
            self.assertEqual(finalist_driver_window(journal, manifest, "rust", seed=1), window)
            for changed in (manifest | {"suite_profile": "cv_quality_gate"},
                            manifest | {"dataset_id": BLOCKED_PROMOTIONS_DATASETS[1]},
                            manifest | {"policy_sha256": "changed"}):
                with self.assertRaises(ValueError):
                    finalist_driver_window(journal, changed, "rust", seed=1)

    def test_transient_darwin_permission_error_does_not_confirm_cleanup(self):
        with patch("os.killpg", side_effect=[PermissionError(), ProcessLookupError()]):
            self.assertTrue(group_alive(1))
            self.assertFalse(group_alive(1))

    def test_torn_suffix_and_invalid_interior(self):
        with tempfile.TemporaryDirectory() as folder:
            journal_path = Path(folder) / "driver.jsonl"
            journal = Journal(journal_path, ORIGIN, DEADLINE, clock=lambda: 101)
            journal.emit("ready", manifest={})
            journal.close()
            with journal_path.open("ab") as writer:
                writer.write(b'{"kind":"incomplete"')
            records, _, torn = read_events(journal_path)
            self.assertTrue(torn)
            self.assertEqual(records[0]["seq"], 0)
            with journal_path.open("ab") as writer:
                writer.write(b"\n")
            with self.assertRaises(ValueError):
                read_events(journal_path)

    def test_sequence_and_clock_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            journal_path = Path(folder) / "driver.jsonl"
            journal_path.write_text(json.dumps({"seq": 1, "kind": "ready", "at_ns": 103}) + "\n")
            with self.assertRaises(ValueError):
                read_events(journal_path)

    def test_admission_checks_its_own_timestamp(self):
        with tempfile.TemporaryDirectory() as folder:
            journal = Journal(Path(folder) / "driver.jsonl", ORIGIN, DEADLINE, clock=lambda: DEADLINE)
            self.assertIsNone(journal.emit("admit", only_before_deadline=True))
            journal.close()
            self.assertEqual(read_events(journal.path)[0], [])

    def test_outcome_timestamp_follows_payload_stage(self):
        with tempfile.TemporaryDirectory() as folder:
            stamps = iter([DEADLINE - 1, DEADLINE + 1])
            journal = Journal(Path(folder) / "driver.jsonl", ORIGIN, DEADLINE, clock=lambda: next(stamps))
            self.assertEqual(journal.emit("outcome", id=1, result={"id": 1}), DEADLINE + 1)
            journal.close()
            rows = read_events(journal.path)[0]
            self.assertEqual(rows[0]["kind"], "payload")
            self.assertEqual(rows[1]["payload_seq"], 0)


def fixture_child(mode):
    if mode == "resistant":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        (Path(os.environ["IRONGOLEM_TIMED_DIR"]) / "descendant-ready").touch()
        time.sleep(120)
        return
    journal = Journal.from_env("driver")
    if mode == "descendant":
        ready = journal.path.with_name("descendant-ready")
        subprocess.Popen([sys.executable, "-B", __file__, "--child", "resistant"])
        while not ready.exists():
            time.sleep(0.005)
    if mode != "startup":
        journal.emit("fixture", phase="ready")
    time.sleep(120)


def process_fixtures(binary, output, window_seconds):
    output.mkdir(parents=True, exist_ok=True)
    modes = [
        ("blocked-startup", [sys.executable, "-B", __file__, "--child", "startup"], 300_000_000),
        ("resistant-descendant", [sys.executable, "-B", __file__, "--child", "descendant"], 500_000_000),
    ]
    for seconds in window_seconds:
        modes.extend([
            (f"rust-{seconds}s", [str(binary), "--timed-fixture"], seconds * 10**9),
            (f"golem-{seconds}s", [sys.executable, "-B", str(Path(__file__).with_name("baseline.py")),
                                  "--timed-fixture"], seconds * 10**9),
        ])
    for name, command, budget in modes:
        folder = output / name
        folder.mkdir()
        result = supervise(command, folder, budget, 2_000_000_000)
        assert result["reason"] == "deadline" and result["group_gone"], (name, result)
        assert result["cleanup_ns"] <= 2_000_000_000, (name, result)
        assert result["deadline_ns"] - result["origin_ns"] == budget
        assert result["term_ns"] >= result["deadline_ns"], result
        if name == "resistant-descendant":
            assert result["kill_ns"] is not None
        if name != "blocked-startup":
            records, _, torn = read_events(folder / "driver.jsonl")
            assert not torn and len(records) == 1 and records[0]["phase"] == "ready", (name, records)
            assert result["origin_ns"] <= records[0]["at_ns"] <= result["deadline_ns"]
        print(name, "cutoff and cleanup passed", result["cleanup_ns"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--child", choices=("startup", "descendant", "resistant"))
    parser.add_argument("--process-fixtures", action="store_true")
    parser.add_argument("--rust-binary", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--window-seconds", nargs="+", type=int, choices=(60, 90), default=[60])
    args, other = parser.parse_known_args()
    if args.child:
        fixture_child(args.child)
    elif args.process_fixtures:
        if not args.rust_binary:
            parser.error("--process-fixtures requires --rust-binary")
        if args.output:
            process_fixtures(args.rust_binary, args.output, args.window_seconds)
        else:
            with tempfile.TemporaryDirectory() as folder:
                process_fixtures(args.rust_binary, Path(folder), args.window_seconds)
    else:
        unittest.main(argv=[sys.argv[0], *other])
