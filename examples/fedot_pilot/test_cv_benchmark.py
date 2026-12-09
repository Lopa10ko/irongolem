import json
import sys
import tempfile
import unittest
from contextlib import contextmanager, redirect_stdout
from copy import deepcopy
from importlib.metadata import version
from io import StringIO
from pathlib import Path
from statistics import mean
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from sklearn.metrics import f1_score

import cv_benchmark as benchmark
import cv_data
from evaluator import FEDOT_REVISION, FIT_SEED, GOLEM_REVISION, THREAD_VARS
from frozen_data import FrozenSplit, json_bytes, write_sealed_split
from graph_catalogue import build_catalogue, canonical_id


def row_labels(rows):
    return np.asarray(rows) % 3


def starter_labels(labels):
    return np.where(labels == 2, 1, labels)


class SuiteFixture(unittest.TestCase):
    datasets = cv_data.DATASETS

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        base = Path(directory.name)
        suite, pins, seals = (base / name for name in ("suite", "pins", "seals"))
        for path in (suite, pins, seals):
            path.mkdir()
        self.args = SimpleNamespace(suite=suite, pins=pins, seal_root=seals, fedot_root=base, golem_root=base)
        catalogue = self.catalogue = build_catalogue()
        self.starter = catalogue["starters"][0]
        self.edit, self.winner = next(
            (edit, graph_id) for edit, neighbors in catalogue["neighbors"][self.starter].items()
            for graph_id in neighbors if graph_id not in catalogue["starters"]
        )
        self.golem_edit, self.golem_winner = next(
            (edit, graph_id) for edit, neighbors in catalogue["neighbors"][self.starter].items()
            for graph_id in neighbors if graph_id not in catalogue["starters"] and graph_id != self.winner
        )
        catalogue_path = suite / "graph-catalogue.json"
        catalogue_path.write_bytes(json_bytes(catalogue) + b"\n")
        timed = self.datasets == cv_data.TIMED_DATASETS
        distinct = self.datasets in (cv_data.DISTINCT_DATASETS, cv_data.TIMED_DATASETS)
        dev, test = list(range(15)), list(range(15, 24))
        source_rows = {"source_rows": list(range(24))} if timed else {}
        validation = [list(range(start, start + 3)) for start in range(0, 15, 3)]
        folds = [(sorted(set(dev) - set(rows)), rows) for rows in validation]
        assignments = {dataset: json_bytes({"dataset": dataset, "test": test, "validation_folds": validation,
                                           **source_rows}) + b"\n"
                       for dataset in self.datasets}
        source_pins = {dataset: {"archive_sha256": cv_data.sha(dataset.encode()), "folds_sha256": cv_data.sha(assignment)}
                       for dataset, assignment in assignments.items()}
        source_payload = json_bytes(source_pins)
        (pins / "sources.json").write_bytes(source_payload)
        pins_digest = cv_data.sha(source_payload)
        self.policy_digest = None
        if distinct:
            policy_name = "TIMED_POLICY" if timed else "POLICY"
            policy_pin = {**getattr(cv_data, policy_name), "source_manifest_sha256": pins_digest}
            policy_patch = patch.object(cv_data, policy_name, policy_pin)
            policy_patch.start()
            self.addCleanup(policy_patch.stop)
            self.rust_binary_digest = "f" * 64
            policy_path = suite / "policy.json"
            benchmark.write_record(policy_path, {**policy_pin, "rust_binary_sha256": self.rust_binary_digest})
            self.policy_digest = benchmark.digest(policy_path)
        for dataset, assignment in assignments.items():
            path = write_sealed_split(
                suite / dataset, np.arange(24, dtype=float).reshape(-1, 1), row_labels(range(24)),
                {"development": dev, "test": test},
                {"dataset": dataset.upper(), "dataset_id": dataset, "profile": cv_data.CV_PROFILE,
                 "dataset_sha256": source_pins[dataset]["archive_sha256"],
                 "folds_sha256": source_pins[dataset]["folds_sha256"],
                 "scikit_learn": version("scikit-learn"), "n_rows": 24, "n_classes": 3, "n_features": 1,
                 **({"policy_sha256": self.policy_digest} if distinct else {}),
                 **({"source_row_ids": source_rows["source_rows"], **cv_data.TIMED_SETTINGS} if timed else {})},
                groups=np.repeat(np.arange(1, 9), 3) if dataset == "har" else None,
            )
            path.with_name("folds.json").write_bytes(assignment)
            (suite / dataset / "sealed").rename(seals / dataset)
            split_manifest = FrozenSplit(path).manifest
            run_path = suite / dataset / "runs"
            run_path.mkdir()
            templates = {driver: self.run_template(split_manifest, folds, driver) for driver in benchmark.DRIVERS}
            for name, (driver, seed) in benchmark.SCHEDULE.items():
                template = templates[driver]
                template["manifest"]["search_seed"] = seed
                benchmark.write_record(run_path / name, template)
        hashes = (
            patch.object(cv_data, "TIMED_SOURCES_SHA256" if timed else
                         "DISTINCT_SOURCES_SHA256" if distinct else "SOURCES_SHA256", pins_digest),
            patch.object(benchmark, "CATALOGUE_SHA256", benchmark.digest(catalogue_path)),
            *([patch.object(cv_data, "TIMED_PIN_DIR", pins)] if timed else []),
        )
        for matching_hash in hashes:
            matching_hash.start()
            self.addCleanup(matching_hash.stop)

    def run_template(self, manifest, folds, driver):
        catalogue = self.catalogue
        expected = benchmark.fold_manifest(folds)
        representative = np.arange(3)
        starter_fitness = -float(f1_score(representative, starter_labels(representative), average="weighted"))
        rows = []
        distinct = self.policy_digest is not None
        batch_seconds = 4 if distinct else 1
        starters = [(gid, None, None) for gid in catalogue["starters"]]
        winner = (self.golem_winner, 0, self.golem_edit) if distinct and driver == "golem" else (self.winner, 0, self.edit)
        if distinct and driver == "rust":
            lineage = starters + [winner]
            occupied = {gid for gid, _, _ in lineage}
            while len(lineage) < 60:
                cohort = lineage[:len(lineage) // 6 * 6]
                child = next((gid, parent, edit) for parent, (parent_gid, _, _) in enumerate(cohort)
                             for edit, neighbors in catalogue["neighbors"][parent_gid].items()
                             for gid in neighbors if gid not in occupied)
                occupied.add(child[0])
                lineage.append(child)
        else:
            lineage = starters + [winner] * 54
        for index, (graph_id, parent, edit) in enumerate(lineage):
            graph = catalogue["graphs"][graph_id]
            slots = []
            for fold in expected:
                labels = row_labels(fold["score_rows"])
                if index == 0:
                    predicted, fitness = starter_labels(labels), starter_fitness
                elif index < 6:
                    predicted, fitness = (labels + 1) % 3, 0.0
                else:
                    predicted, fitness = labels, -1.0
                slots.append({
                    **{key: value for key, value in fold.items() if key != "score_rows"},
                    "status": "scored", "root_fit_invoked": True, "node_fits": len(graph["nodes"]),
                    "fit_seconds": 0.1, "score_seconds": 0.01,
                    "fitness": fitness,
                    "labels": predicted.tolist(),
                })
            rows.append({
                "id": index, "graph_id": graph_id, "graph": graph, "parent_id": parent,
                "generation": index // 6, "edit": edit,
                "elapsed_search_seconds": batch_seconds * (index // 6 + 1), "charged_slots": 5,
                "fitness": slots[0]["fitness"], "folds": slots,
            })
        run = {
            "implementation": driver,
            "manifest": {
                **manifest, "fedot_revision": FEDOT_REVISION, "golem_revision": GOLEM_REVISION,
                "fit_budget": 300, "cv_folds": expected, "max_attempts": 60, "max_steps": 9,
                "fit_seed": FIT_SEED, "backend": "cpu", "workers": 1,
                "threads": dict.fromkeys(THREAD_VARS, 1) | {"torch": 1, "torch_interop": 1},
                "operation_groups": [["scaling", "normalization", "poly_features"], ["logit", "knn"]],
                "starting_graphs": [catalogue["graphs"][graph_id] for graph_id in catalogue["starters"]],
                "model_settings": "pinned operation defaults",
                "catalogue_sha256": cv_data.sha(json_bytes(catalogue) + b"\n"),
                **dict.fromkeys(benchmark.ENVIRONMENT, "synthetic"),
            },
            "stop_reason": "evaluation_limit", "evolution_steps": 9, "interruption": None, "refit": None,
            "search_started_unix_ns": manifest["frozen_at_unix_ns"] + 1,
            "winner_selected_unix_ns": manifest["frozen_at_unix_ns"] + 2,
            "counts": {"attempted": 60, "successful": 60, "failed": 0, "reused": 2,
                       "charged_slots": 300, "root_fit_invocations": 300, "unknown_root_fits": 0},
            "evaluations": rows, "winner": {key: rows[6][key] for key in ("id", "graph_id", "graph", "fitness")},
            "batches": [{"ids": list(range(start, start + 6)), "elapsed_search_seconds": batch_seconds * (start // 6 + 1),
                         "round_trip_seconds": 3.8, "worker_seconds": 3.5}
                        for start in range(0, 60, 6)],
        }
        if distinct:
            run["manifest"].update(search_policy=cv_data.DISTINCT_POLICY if driver == "rust" else cv_data.GOLEM_POLICY,
                                   python="3.10.13", dependencies=["scikit-learn==1.6.1", "numpy==1.26.4"])
            if driver == "rust":
                run["manifest"]["rust_binary_sha256"] = self.rust_binary_digest
                run["counts"].update(distinct_graphs=60, filtered_edits=27)
                run["filtered_edits_by_generation"] = list(range(0, 28, 3))
        return run

    def run_path(self, dataset=None, name="rust-1.json"):
        return self.args.suite / (dataset or self.datasets[0]) / "runs" / name

    def freeze(self):
        with redirect_stdout(StringIO()):
            benchmark.freeze(self.args)
        return benchmark.read_record(self.args.suite / "selection.json")

    def read_report(self):
        with redirect_stdout(StringIO()):
            benchmark.compare(self.args)
        return (self.args.suite / "comparison.md").read_text()

    @contextmanager
    def stub_scorer(self, *, gains=None, failures=()):
        gains = {} if gains is None else gains
        visits = []
        starter = self.starter
        runtime = getattr(self, "runtime", {})

        class DummyEvaluator:
            np = np
            features = np.array([0.0])

            def __init__(self, _fedot, _golem, _cache, split_path, *, branching):
                assert branching
                self.frozen = FrozenSplit(split_path)
                self.dataset = self.frozen.manifest["dataset_id"]
                self.manifest = runtime

            @contextmanager
            def fit_rng(self):
                yield

            def restore(self, graph):
                return self.dataset, canonical_id(graph), len(graph["nodes"])

            def inputs(self, rows, with_targets):
                assert rows == self.frozen.manifest["splits"]["development"]
                assert with_targets
                return SimpleNamespace(idx=rows, target=row_labels(rows))

            def input_data(self, rows, features, targets):
                assert targets is None and np.array_equal(np.asarray(rows), features[:, 0])
                return SimpleNamespace(idx=rows, target=targets)

            def measure(self, data, targets, labels):
                assert data.target is None
                return -float(f1_score(targets, labels, average="weighted"))

        class DummyExecution:
            def __init__(self, pipeline):
                self.dataset, self.graph, self.n_nodes = pipeline
                self.root_fit_invoked = False
                self.node_fits = self.node_predictions = 0

            def execute(self, data, *, fitting):
                stage = "refit" if fitting else "predict"
                visits.append((stage, self.dataset, self.graph))
                if fitting:
                    assert data.target is not None
                    self.root_fit_invoked = True
                    self.node_fits = self.n_nodes
                else:
                    assert data.target is None
                    self.node_predictions = self.n_nodes
                if (stage, self.dataset, self.graph) in failures:
                    raise RuntimeError(f"synthetic {stage} failure")
                labels = row_labels(data.idx)
                mode = gains.get((self.dataset, self.graph), gains.get(self.dataset, "gain"))
                if self.graph == starter or mode == "tie":
                    labels = starter_labels(labels)
                elif mode == "loss":
                    labels = (labels + 1) % 3
                return SimpleNamespace(idx=data.idx, predict=labels)

        read_features, read_labels = benchmark.open_holdout, benchmark.open_labels

        def features(directory, *args):
            refits = benchmark.read_record(self.args.suite / benchmark.REFITS)["datasets"]
            self.assertEqual(set(refits), set(self.datasets))
            self.assertTrue(all(entry["graphs"] for entry in refits.values()))
            visits.append(("features", directory.name))
            return read_features(directory, *args)

        def labels(directory, *args):
            predictions = benchmark.read_record(self.args.suite / benchmark.PREDICTIONS)["datasets"]
            self.assertEqual(set(predictions), set(self.datasets))
            self.assertTrue(all(entry["graphs"] for entry in predictions.values()))
            visits.append(("labels", directory.name))
            return read_labels(directory, *args)

        with (patch.object(benchmark, "Evaluator", DummyEvaluator),
              patch.dict(sys.modules, {"dag_evaluator": SimpleNamespace(DagExecution=DummyExecution)}),
              patch.object(benchmark, "open_holdout", features),
              patch.object(benchmark, "open_labels", labels), redirect_stdout(StringIO())):
            yield visits


class SuiteTest(SuiteFixture):
    def test_freeze_validates_schedule_folds_ledger_labels_and_earliest_tie(self):
        run_path = self.run_path()
        valid_bytes = run_path.read_bytes()
        run_path.unlink()
        with self.assertRaisesRegex(ValueError, "exactly the 20"):
            self.freeze()
        run_path.write_bytes(valid_bytes)
        for key, value, message in (
            ("root_fit_invocations", 299, "fit ledger"),
            ("fitness", -0.75, "pooled F1"),
            ("fit_rows_sha256", "0" * 64, "fold provenance"),
            ("catalogue_sha256", "0" * 64, "benchmark manifest"),
            ("id", 7, "earliest best"),
        ):
            with self.subTest(key=key):
                run = json.loads(valid_bytes)
                field = {
                    "root_fit_invocations": run["counts"], "fitness": run["evaluations"][6],
                    "fit_rows_sha256": run["evaluations"][6]["folds"][0],
                    "catalogue_sha256": run["manifest"], "id": run["winner"],
                }[key]
                field[key] = value
                run_path.write_bytes(json_bytes(run))
                with self.assertRaisesRegex(ValueError, message):
                    self.freeze()
        run_path.write_bytes(valid_bytes)
        require_no_sealed = all(not (self.args.suite / dataset / "sealed").exists() for dataset in cv_data.DATASETS)
        self.assertTrue(require_no_sealed)
        selection = self.freeze()
        self.assertEqual(selection["datasets"]["har"]["starter"]["graph_id"], self.starter)
        self.assertEqual(selection["datasets"]["har"]["runs"]["rust-1.json"]["winner"]["id"], 6)
        self.assertEqual(sum(len(ds["runs"]) for ds in selection["datasets"].values()), 40)

    def test_score_rejects_input_changes_before_refit_or_test_access(self):
        self.freeze()
        for path in (
            self.run_path("students", "golem-10.json"), self.args.suite / "selection.json",
            self.args.suite / "graph-catalogue.json", self.args.suite / "har/development/folds.json",
            self.args.suite / "har/development/split.json", self.args.suite / "students/development/development.npz",
        ):
            with self.subTest(path=path):
                original = path.read_bytes()
                path.write_bytes(original + b" ")
                with patch.object(benchmark, "Evaluator") as evaluator, patch.object(
                    benchmark, "open_holdout"
                ) as features, patch.object(benchmark, "open_labels") as labels:
                    with self.assertRaises(ValueError):
                        benchmark.score(self.args)
                    evaluator.assert_not_called()
                    features.assert_not_called()
                    labels.assert_not_called()
                path.write_bytes(original)

    def test_score_persists_both_datasets_before_label_access_and_rechecks_evidence(self):
        from threadpoolctl import threadpool_limits

        self.freeze()
        with threadpool_limits(limits=2), self.stub_scorer() as visits:
            benchmark.score(self.args)
        refits = benchmark.read_record(self.args.suite / benchmark.REFITS)["datasets"]
        self.assertTrue(all(pool["threads"] == 1 for entry in refits.values() for pool in entry["thread_pools"]))
        self.assertEqual([stage for stage, *_ in visits], [
            "refit", "refit", "refit", "refit", "features", "predict", "predict",
            "features", "predict", "predict", "labels", "labels",
        ])
        self.assertEqual(len(set(visits)), len(visits))
        report = self.read_report()
        self.assertEqual(report.count("Eligible pairs **10/10**"), 2)
        for driver in benchmark.DRIVERS:
            self.assertIn(f"{driver} **reliable**", report)
        path = self.args.suite / benchmark.SCORES
        contents = benchmark.read_record(path)
        edited = deepcopy(contents)
        edited["datasets"]["har"]["labels_opened_unix_ns"] = edited["events"]["refits_persisted_unix_ns"]
        path.write_bytes(json_bytes(edited))
        with self.assertRaisesRegex(ValueError, "phase order"):
            self.read_report()
        contents["datasets"]["har"]["graphs"][self.winner]["test_f1"] = 0
        path.write_bytes(json_bytes(contents))
        with self.assertRaisesRegex(ValueError, "test F1 disagrees"):
            self.read_report()

    def test_shorter_pair_failed_test_and_single_dataset_gain(self):
        path = self.run_path("students", "rust-1.json")
        run = benchmark.read_record(path)
        run.update(stop_reason="generation_limit", evaluations=run["evaluations"][:54], batches=run["batches"][:9])
        run["counts"].update(attempted=54, successful=54, charged_slots=270, root_fit_invocations=270)
        path.write_bytes(json_bytes(run))
        self.freeze()
        with self.stub_scorer(failures=[("predict", "students", self.winner)]):
            benchmark.score(self.args)
        report = self.read_report()
        self.assertIn("Eligible pairs **10/10**", report)
        self.assertIn("Eligible pairs **0/10**", report)
        self.assertIn("rust incomplete fit work", report)
        self.assertIn("synthetic predict failure", report)
        self.assertEqual(report.count("**unestablished** (students has incomplete pairs)"), 2)

    def test_complete_pairs_with_a_gain_on_only_one_dataset(self):
        self.freeze()
        with self.stub_scorer(gains={"har": "gain", "students": "tie"}):
            benchmark.score(self.args)
        report = self.read_report()
        self.assertEqual(report.count("Eligible pairs **10/10**"), 2)
        self.assertEqual(report.count("10 ties"), 2)
        self.assertEqual(report.count("**unestablished** (students lower bound is at or below zero)"), 2)

    def test_failed_or_disagreeing_starters_leave_dataset_unavailable(self):
        startup_path = self.run_path("har", "golem-2.json")
        original = benchmark.read_record(startup_path)
        startup = {
            "implementation": "golem", "stop_reason": "evaluator_startup_failed", "interruption": "fixture",
            "evolution_steps": 0, "evaluations": [], "counts": dict.fromkeys(original["counts"], 0),
            "winner": None, "refit": None,
            "manifest": {key: original["manifest"][key] for key in (
                "dataset_id", "frozen_split_sha256", "folds_sha256", "profile", "search_seed",
                "catalogue_sha256", "fit_budget",
            )},
        }
        startup_path.write_bytes(json_bytes(startup))
        for dataset in cv_data.DATASETS:
            path = self.run_path(dataset)
            run = benchmark.read_record(path)
            row = run["evaluations"][0]
            if dataset == "har":
                slots = row["folds"]
                for index, slot in enumerate(slots):
                    del slot["fitness"], slot["labels"]
                    slot.update(status="failed" if index == 0 else "skipped", root_fit_invoked=index == 0,
                                node_fits=slot["node_fits"] if index == 0 else 0)
                slots[0]["error"] = row["error"] = {"stage": "fit", "message": "synthetic fold failure"}
                del row["fitness"]
                run["counts"].update(successful=59, failed=1, root_fit_invocations=296)
            else:
                for slot in row["folds"]:
                    slot.update(labels=[0, 1, 2], fitness=-1.0)
                row["fitness"] = -1.0
                run["winner"] = {key: row[key] for key in ("id", "graph", "graph_id", "fitness")}
            path.write_bytes(json_bytes(run))
        selection = self.freeze()["datasets"]
        self.assertIsNone(selection["har"]["starter"])
        self.assertIn("missing or failed starters", selection["har"]["starter_unavailable"])
        self.assertIn("golem-2.json", selection["har"]["starter_unavailable"])
        self.assertIsNone(selection["students"]["starter"])
        self.assertIn("inconsistent scores", selection["students"]["starter_unavailable"])
        with self.stub_scorer(failures=[("refit", "har", self.winner)]) as visits:
            benchmark.score(self.args)
        self.assertNotIn(("predict", "har", self.winner), visits)
        report = self.read_report()
        self.assertIn("synthetic refit failure", report)
        self.assertEqual(report.count("Shared best starter unavailable"), 2)

    def test_interrupted_slots_and_matched_checkpoints(self):
        run = benchmark.read_record(self.run_path())
        for row in run["evaluations"][-6:]:
            del row["fitness"]
            row["error"] = {"stage": "dispatch", "message": "synthetic interruption"}
            row["folds"] = [{"fold": fold, "status": "interrupted", "root_fit_invoked": None} for fold in range(5)]
        run.update(stop_reason="evaluator_interrupted", interruption="synthetic interruption",
                   winner=None, winner_selected_unix_ns=None)
        run["counts"].update(root_fit_invocations=270, unknown_root_fits=30, failed=6, successful=54)
        self.run_path().write_bytes(json_bytes(run))
        isolated = self.run_path("har", "rust-2.json")
        complete_run = benchmark.read_record(isolated)
        last = deepcopy(run["evaluations"][-1])
        last["error"]["stage"] = "exchange"
        complete_run["evaluations"][-1] = last
        complete_run["counts"].update(root_fit_invocations=295, unknown_root_fits=5, failed=1, successful=59)
        isolated.write_bytes(json_bytes(complete_run))
        selection = self.freeze()["datasets"]
        self.assertIsNone(selection["har"]["runs"]["rust-1.json"]["winner"])
        self.assertEqual(selection["har"]["runs"]["rust-2.json"]["winner"]["id"], 6)
        self.assertEqual(benchmark.checkpoint(run, 240), (240, 0, 1.0, 8))
        self.assertEqual(benchmark.checkpoint(run, 300), (270, 30, None, None))
        self.assertEqual(benchmark.checkpoint(run, 25), (25, 0, 0.5555555555555555, None))


class DistinctSuiteTest(SuiteFixture):
    datasets = cv_data.DISTINCT_DATASETS

    def test_freeze_validates_driver_policy_distinct_graphs_and_parents(self):
        rust_path = self.run_path()
        rust_bytes = rust_path.read_bytes()
        golem_path = self.run_path(name="golem-1.json")
        golem_bytes = golem_path.read_bytes()
        for path, key, value in (
            (rust_path, "policy_sha256", "0" * 64),
            (rust_path, "rust_binary_sha256", "0" * 64),
            (golem_path, "search_policy", cv_data.DISTINCT_POLICY),
        ):
            with self.subTest(key=key):
                original = path.read_bytes()
                run = json.loads(original)
                run["manifest"][key] = value
                path.write_bytes(json_bytes(run))
                with self.assertRaisesRegex(ValueError, "different benchmark manifest"):
                    self.freeze()
                path.write_bytes(original)

        run = json.loads(rust_bytes)
        run["manifest"]["python"] = "3.11.0"
        rust_path.write_bytes(json_bytes(run))
        with self.assertRaisesRegex(ValueError, "pinned Python environment"):
            self.freeze()

        run = json.loads(rust_bytes)
        rows = run["evaluations"]
        rows[7] = {**rows[6], "id": 7}
        rust_path.write_bytes(json_bytes(run))
        with self.assertRaisesRegex(ValueError, "repeats a graph"):
            self.freeze()

        run = json.loads(rust_bytes)
        rows = run["evaluations"]
        occupied = {row["graph_id"] for row in rows[:7]}
        edit, graph_id = next((edit, gid) for edit, neighbors in self.catalogue["neighbors"][self.winner].items()
                              for gid in neighbors if gid not in occupied)
        rows[7].update(parent_id=6, graph_id=graph_id, edit=edit, graph=self.catalogue["graphs"][graph_id])
        rust_path.write_bytes(json_bytes(run))
        with self.assertRaisesRegex(ValueError, "same-generation parent"):
            self.freeze()

        run = json.loads(rust_bytes)
        row = run["evaluations"][0]
        del row["fitness"]
        row["error"] = {"stage": "fit", "message": "synthetic failure"}
        for index, slot in enumerate(row["folds"]):
            del slot["fitness"], slot["labels"]
            slot.update(status="failed" if index == 0 else "skipped", root_fit_invoked=index == 0,
                        node_fits=slot["node_fits"] if index == 0 else 0)
        row["folds"][0]["error"] = row["error"]
        rust_path.write_bytes(json_bytes(run))
        with self.assertRaisesRegex(ValueError, "unscored or same-generation parent"):
            self.freeze()

        run = json.loads(rust_bytes)
        run["filtered_edits_by_generation"][2] = 0
        rust_path.write_bytes(json_bytes(run))
        with self.assertRaisesRegex(ValueError, "filtered edit accounting"):
            self.freeze()

        run = json.loads(rust_bytes)
        run["stop_reason"] = "no_valid_offspring"
        rust_path.write_bytes(json_bytes(run))
        with self.assertRaisesRegex(ValueError, "terminal generation"):
            self.freeze()
        rust_path.write_bytes(rust_bytes)
        self.assertEqual(golem_path.read_bytes(), golem_bytes)
        selection = self.freeze()
        self.assertEqual(selection["policy_sha256"], self.policy_digest)
        self.assertEqual(sum(len(ds["runs"]) for ds in selection["datasets"].values()), 40)

    def test_policy_and_modified_choice_block_every_test_access(self):
        self.freeze()
        suite = self.args.suite
        policy = suite / "policy.json"
        selection_path, receipt = suite / "selection.json", suite / "selection.sha256"
        policy_bytes = policy.read_bytes()
        with (patch.object(benchmark, "Evaluator") as evaluator,
              patch.object(benchmark, "open_holdout") as features,
              patch.object(benchmark, "open_labels") as labels):
            policy.write_bytes(policy_bytes + b" ")
            with self.assertRaisesRegex(ValueError, "policy fingerprint"):
                benchmark.score(self.args)
            policy.write_bytes(policy_bytes)
            selection = benchmark.read_record(selection_path)
            selection["datasets"]["waveform"]["runs"]["rust-1.json"]["winner"]["graph_id"] = self.golem_winner
            selection_path.write_bytes(json_bytes(selection))
            receipt.write_text(benchmark.digest(selection_path) + "\n")
            with self.assertRaisesRegex(ValueError, "Frozen choices"):
                benchmark.score(self.args)
        evaluator.assert_not_called()
        features.assert_not_called()
        labels.assert_not_called()

    def test_joint_single_contrast_single_dataset_and_negative_results(self):
        self.freeze()
        for scenario, modes, statements in (
            ("positive", {(dataset, self.golem_winner): "loss" for dataset in self.datasets},
             ("Rust vs GOLEM **reliable**", "Rust vs starter **reliable**", "best starter **reliable**")),
            ("starter only", {}, ("Rust vs GOLEM **unestablished**", "Rust vs starter **reliable**",
                                  "Rust vs GOLEM TEST gains show 0 wins, 10 ties")),
            ("GOLEM only", {(dataset, self.golem_winner): "loss" for dataset in self.datasets}
             | dict.fromkeys(self.datasets, "tie"), ("Rust vs GOLEM **reliable**", "Rust vs starter **unestablished**",
                                                    "Rust vs starter TEST gains show 0 wins, 10 ties")),
            ("one dataset", {("vertebral", self.golem_winner): "loss", "waveform": "tie"},
             ("Rust vs GOLEM **unestablished** (waveform lower bound", "Rust vs starter **unestablished** (waveform lower bound")),
            ("negative", {(dataset, self.winner): "loss" for dataset in self.datasets},
             ("Rust vs GOLEM TEST gains show 0 wins, 0 ties, 10 losses", "best starter **unestablished**")),
        ):
            with self.subTest(scenario=scenario), self.stub_scorer(gains=modes) as visits:
                benchmark.score(self.args)
                stages = [visit[0] for visit in visits]
                self.assertEqual(stages[:6], ["refit"] * 6)
                self.assertEqual(stages[-2:], ["labels", "labels"])
                self.assertEqual(stages.count("features"), 2)
                self.assertEqual(stages.count("predict"), 6)
                report = self.read_report()
                self.assertEqual(report.count("Eligible pairs **10/10**"), 2)
                for statement in statements:
                    self.assertIn(statement, report)
                self.assertIn("| 1 | 30 | rust | 30 / 0 /", report)
                self.assertIn("| 1 | 30 | golem | 30 / 0 /", report)
                self.assertIn("6 / 0 / 0 | 0.555556 | 4.000000 | 3.000000 / 0.300000 / 0.200000", report)
                self.assertIn("0.300000 | 0.200000 | 1.000000 |", report)
                for name in (benchmark.REFITS, benchmark.PREDICTIONS, benchmark.SCORES):
                    (self.args.suite / name).unlink()

    def test_short_and_interrupted_runs_stay_in_the_schedule(self):
        short = self.run_path()
        run = benchmark.read_record(short)
        run["evaluations"].pop()
        run["batches"][-1]["ids"].pop()
        run.update(stop_reason="generation_limit")
        run["counts"].update(attempted=59, successful=59, charged_slots=295, root_fit_invocations=295,
                             distinct_graphs=59)
        short.write_bytes(json_bytes(run))
        interrupted = self.run_path("waveform")
        run = benchmark.read_record(interrupted)
        for row in run["evaluations"][-6:]:
            del row["fitness"]
            row["error"] = {"stage": "dispatch", "message": "synthetic interruption"}
            row["folds"] = [{"fold": fold, "status": "interrupted", "root_fit_invoked": None} for fold in range(5)]
        run.update(stop_reason="evaluator_interrupted", interruption="synthetic", winner=None,
                   winner_selected_unix_ns=None)
        run["counts"].update(successful=54, failed=6, root_fit_invocations=270, unknown_root_fits=30)
        interrupted.write_bytes(json_bytes(run))
        selection = self.freeze()
        self.assertEqual(selection["datasets"]["vertebral"]["runs"]["rust-1.json"]["stop_reason"], "generation_limit")
        self.assertIsNone(selection["datasets"]["waveform"]["runs"]["rust-1.json"]["winner"])
        with self.stub_scorer(gains={(dataset, self.golem_winner): "loss" for dataset in self.datasets}):
            benchmark.score(self.args)
        report = self.read_report()
        self.assertEqual(report.count("Eligible pairs **9/10**"), 2)
        self.assertIn("rust incomplete fit work", report)
        self.assertIn("rust winner test F1 unavailable", report)
        self.assertIn("| 1 | 300 | rust | 270 / 30 /", report)
        self.assertIn("best starter **unestablished**", report)

    def test_pinned_startup_failure_is_recordable_before_model_fit(self):
        path = self.run_path()
        run = benchmark.read_record(path)
        failure = {
            "implementation": "rust", "stop_reason": "evaluator_startup_failed", "interruption": "fixture",
            "evolution_steps": 0, "evaluations": [], "counts": dict.fromkeys(run["counts"], 0),
            "winner": None, "refit": None,
            "manifest": {key: run["manifest"][key] for key in (
                "dataset_id", "frozen_split_sha256", "folds_sha256", "profile", "search_seed",
                "catalogue_sha256", "fit_budget", "policy_sha256", "search_policy",
            )},
        }
        path.write_bytes(json_bytes(failure))
        selection = self.freeze()["datasets"]["vertebral"]
        self.assertEqual(selection["runs"]["rust-1.json"]["stop_reason"], "evaluator_startup_failed")
        self.assertIsNone(selection["starter"])


class TimedSuiteTest(SuiteFixture):
    datasets = cv_data.TIMED_DATASETS

    def setUp(self):
        super().setUp()
        import test_cv_evaluator

        self.runtime = dict.fromkeys(benchmark.ENVIRONMENT, "synthetic") | {
            "python": "3.10.18 (fixture)", "dependencies": ["scikit-learn==1.6.1", "numpy==1.26.4"],
        }
        for dataset in self.datasets:
            work = self.args.suite / dataset
            development = work / "development"
            split = FrozenSplit(development / "split.json")
            folds = cv_data.cv_folds(split, development / "folds.json")
            rust, golem = [self.run_template(split.manifest, folds, driver) for driver in benchmark.DRIVERS]
            for run in (rust, golem):
                run["evaluations"] = run["evaluations"][:6]
                matrix = {"shape": [3, 1], "sha256": "a" * 64}
                for row in run["evaluations"]:
                    for slot in row["folds"]:
                        slot["root_matrices"] = {"fit": matrix, "predict": matrix}
            report = work / benchmark.PARITY
            parity = {"manifest": rust["manifest"], "starters": rust["evaluations"]}
            benchmark.write_record(report, parity)
            with patch.object(test_cv_evaluator, "verify_live", return_value=(parity, golem)), redirect_stdout(StringIO()):
                benchmark.verify_parity(SimpleNamespace(development=development, report=report))
            self.assertEqual(benchmark.read_record(work / benchmark.STARTER)["winner"]["graph_id"], self.starter)

        def fixture_replay(suite, dataset, driver, seed, run, catalogue):
            names = self.args.suite / dataset / "runs" / f"{driver}-{seed}.events"
            if benchmark.digest(names) != run["timed"]["journals"]["digest"]:
                raise ValueError("Timed journal fingerprint changed")
            return run

        self.replay = patch.dict(sys.modules, {"timed": SimpleNamespace(verify_record=fixture_replay)})
        self.replay.start()
        self.addCleanup(self.replay.stop)
        for dataset in self.datasets:
            for name in benchmark.SCHEDULE:
                self.run_path(dataset, name).with_suffix(".events").write_bytes(b"synthetic journal")

    def run_template(self, manifest, folds, driver):
        run = super().run_template(manifest, folds, driver)
        run["manifest"].update(dict.fromkeys(benchmark.ENVIRONMENT, "synthetic") | {
            "python": "3.10.18 (fixture)", "dependencies": ["scikit-learn==1.6.1", "numpy==1.26.4"],
        })
        for key in ("fit_budget", "max_attempts", "max_steps"):
            del run["manifest"][key]
        run["manifest"]["rust_binary_sha256"] = self.rust_binary_digest
        rows = run["evaluations"][:7 if driver == "rust" else 8]
        origin = 100_000_000_000
        for row, second in zip(rows, (1, 2, 3, 4, 7, 15, 45, 60), strict=False):
            row["completed_ns"] = origin + second * 10**9
        run.update(evaluations=rows, stop_reason="deadline")
        run["counts"].update(attempted=len(rows) + 1, successful=len(rows), distinct_graphs=7, incomplete=1, late=0,
                             root_fit_invocations=len(rows) * 5 + 1, unknown_root_fits=1)
        run["timed"] = {"origin_ns": origin, "deadline_ns": origin + 60 * 10**9, "elapsed_ns": 60 * 10**9,
                        "cleanup_ns": 10**6, "startup_ns": 10**7, "ready": True, "valid": True,
                        "violations": [], "checkpoints": benchmark.timed_checkpoints(rows, origin),
                        "journals": {"digest": cv_data.sha(b"synthetic journal")}}
        return run

    def test_freeze_rejects_wrong_manifest_runtime_missing_runs_and_inconsistent_checkpoints(self):
        path = self.run_path()
        original = path.read_bytes()
        for key, value in (("policy_sha256", "0" * 64), ("python", "3.11.0"), ("workers", 2),
                           ("rust_binary_sha256", "0" * 64)):
            with self.subTest(key=key):
                run = json.loads(original)
                run["manifest"][key] = value
                path.write_bytes(json_bytes(run))
                with self.assertRaisesRegex(ValueError, "different benchmark manifest"):
                    self.freeze()
        path.unlink()
        with self.assertRaisesRegex(ValueError, "exactly the 20 scheduled terminal records"):
            self.freeze()
        run = json.loads(original)
        run["timed"]["checkpoints"]["15"]["distinct_predictions"] += 1
        path.write_bytes(json_bytes(run))
        with self.assertRaisesRegex(ValueError, "checkpoints disagree"):
            self.freeze()
        run = json.loads(original)
        run["evaluations"][6]["folds"][0]["labels"][0] = 1
        path.write_bytes(json_bytes(run))
        with self.assertRaisesRegex(ValueError, "fold F1 disagrees"):
            self.freeze()
        path.write_bytes(original)
        selection = self.freeze()
        self.assertEqual(sum(len(dataset["runs"]) for dataset in selection["datasets"].values()), 40)

    def test_tampered_run_starter_parity_and_journal_block_holdout(self):
        self.freeze()
        suite = self.args.suite
        with (patch.object(benchmark, "Evaluator") as evaluator,
              patch.object(benchmark, "open_holdout") as features,
              patch.object(benchmark, "open_labels") as labels):
            for path, error in ((self.run_path(), "Frozen run"),
                                (suite / self.datasets[1] / benchmark.STARTER, "Frozen choices"),
                                (suite / self.datasets[1] / benchmark.PARITY, "starter evidence"),
                                (self.run_path().with_suffix(".events"), "Timed journal fingerprint")):
                with self.subTest(path=path.name):
                    original = path.read_bytes()
                    path.write_bytes(original + b" ")
                    with self.assertRaisesRegex(ValueError, error):
                        benchmark.score(self.args)
                    path.write_bytes(original)
        evaluator.assert_not_called()
        features.assert_not_called()
        labels.assert_not_called()

    def test_report_covers_positive_negative_tied_intervals_and_phase_order(self):
        self.freeze()
        modes = dict.fromkeys(((dataset, self.golem_winner) for dataset in self.datasets), "loss")
        with self.stub_scorer(gains=modes) as visits:
            benchmark.score(self.args)
        self.assertEqual([visit[0] for visit in visits],
                         ["refit"] * 6 + ["features"] + ["predict"] * 3 + ["features"] + ["predict"] * 3 + ["labels"] * 2)
        report = self.read_report()
        self.assertEqual(report.count("Eligible pairs **10/10**"), 2)
        self.assertEqual(report.count("Adjusted interval **["), 6)
        self.assertIn("Rust vs GOLEM **positive**", report)
        self.assertIn("Rust vs starter **positive**", report)
        self.assertIn("GOLEM vs starter **negative**", report)
        self.assertIn("| 1 | 15 | 6 / 6 / 2 | 6 / 6 / 2 | +0 / +0 |", report)
        self.assertIn("| 1 | 60 | 7 / 7 / 3 | 8 / 7 / 3 | -1 / +0 |", report)
        for file in (benchmark.REFITS, benchmark.PREDICTIONS, benchmark.SCORES):
            (self.args.suite / file).unlink()
        with self.stub_scorer(gains=dict.fromkeys(self.datasets, "tie")):
            benchmark.score(self.args)
        report = self.read_report()
        self.assertEqual(report.count("Adjusted interval **[+0.0000000000, +0.0000000000]** (unestablished)"), 6)
        self.assertIn("Rust vs GOLEM **unestablished**", report)

    def test_valid_zero_and_invalid_runs_are_retained_and_ineligible_for_quality(self):
        for dataset, ready in zip(self.datasets, (False, True), strict=True):
            path = self.run_path(dataset)
            run = benchmark.read_record(path)
            run["winner"] = None
            run["timed"].update(ready=ready, valid=not ready, violations=["late admission"] if ready else [])
            if not ready:
                run["evaluations"] = []
                run["counts"] = dict.fromkeys(run["counts"], 0)
                run["timed"].update(startup_ns=None, checkpoints=benchmark.timed_checkpoints([], run["timed"]["origin_ns"]))
                run["manifest"] = {key: run["manifest"][key] for key in (
                    "dataset_id", "frozen_split_sha256", "folds_sha256", "profile", "policy_sha256", "search_seed",
                    "catalogue_sha256", "search_policy", "rust_binary_sha256",
                )}
            path.write_bytes(json_bytes(run))
        self.freeze()
        with self.stub_scorer():
            benchmark.score(self.args)
        report = self.read_report()
        self.assertEqual(report.count("Eligible pairs **9/10**"), 2)
        self.assertEqual(report.count("Adjusted interval **unavailable**"), 6)
        self.assertIn("| 1 | 60 | 0 / 0 / 0 | 8 / 7 / 3 | -8 / -7 |", report)
        self.assertIn("| 1 | 60 | 7 / 7 / 3 | 8 / 7 / 3 | — |", report)
        self.assertIn("Invalid timing (late admission)", report)
        self.assertIn("rust winner test F1 unavailable", report)

    def test_real_journal_replay_keeps_scored_failed_and_partial_work_distinct(self):
        self.replay.stop()
        from timed import Journal, journal_path, terminal_record, write_json

        suite, dataset = self.args.suite, self.datasets[0]
        development = suite / dataset / "development"
        split = FrozenSplit(development / "split.json")
        folds = benchmark.fold_manifest(cv_data.cv_folds(split, development / "folds.json"))
        run = benchmark.read_record(self.run_path())
        origin, deadline = run["timed"]["origin_ns"], run["timed"]["deadline_ns"]
        directory = journal_path(suite, dataset, "rust", 1)
        directory.mkdir(parents=True)
        write_json(directory / "run-inputs.json", {"implementation": "rust", "manifest": run["manifest"]})
        write_json(directory / "supervisor.json", {"origin_ns": origin, "deadline_ns": deadline,
                   "trigger_ns": deadline, "finished_ns": deadline + 100, "cleanup_ns": 100,
                   "reason": "deadline", "group_gone": True, "returncode": -15, "launch_error": None})
        now = origin
        driver = Journal(directory / "driver.jsonl", origin, deadline, clock=lambda: now)
        worker = Journal(directory / "worker.jsonl", origin, deadline, clock=lambda: now)
        try:
            driver.emit("ready", manifest=run["manifest"])
            for row in run["evaluations"][:3]:
                ident = row["id"]
                now = row["completed_ns"] - 10
                driver.emit("admit", **{key: row[key] for key in ("id", "graph_id", "parent_id", "edit", "generation")})
                if ident == 2:
                    worker.emit("fold_start", id=ident, fold=0)
                    break
                now += 10
                if ident == 1:
                    del row["fitness"]
                    row["error"] = {"stage": "fit", "message": "synthetic failure"}
                    for i, slot in enumerate(row["folds"]):
                        del slot["fitness"], slot["labels"]
                        slot.update(status="failed" if not i else "skipped", root_fit_invoked=False, node_fits=0)
                    row["folds"][0]["error"] = row["error"]
                driver.emit("outcome", id=ident, result=row)
        finally:
            driver.close()
            worker.close()
        policy, _ = cv_data.read_policy(suite)
        terminal = terminal_record(directory, policy, self.catalogue)
        best = benchmark.validate_timed_run(suite, terminal, "rust", 1, split.manifest, folds, self.catalogue,
                                            row_labels(range(24)), policy, self.runtime)
        self.assertEqual(best["id"], 0)
        self.assertEqual(terminal["counts"],
                         {"attempted": 3, "successful": 1, "distinct_graphs": 1, "failed": 1, "incomplete": 1,
                          "late": 0, "root_fit_invocations": 5, "unknown_root_fits": 1, "reused": 0,
                          "node_fits": 5 * len(best["graph"]["nodes"])})


class BootstrapTest(unittest.TestCase):
    def test_exact_ties_with_the_full_replicate_count(self):
        targets = [0, 0, 1, 2, 0, 1, 1, 2, 2]
        predictions = {"starter": starter_labels(np.asarray(targets))}
        pairs = [dict.fromkeys(benchmark.DRIVERS, "starter")] * 10
        with patch.object(np, "quantile", wraps=np.quantile) as quantile:
            bounds = benchmark.paired_bounds(targets, predictions, "starter", pairs,
                                             groups=[11, 11, 11, 2, 2, 2, 2, 53, 53])
        self.assertEqual(bounds, {"rust": 0.0, "golem": 0.0})
        self.assertEqual(quantile.call_count, 2)
        for call in quantile.call_args_list:
            self.assertEqual(len(call.args[0]), 10000)
            self.assertEqual(call.args[1], 0.0125)
            self.assertEqual(call.kwargs["method"], "linear")

    def test_draws_match_independent_grouped_and_stratified_resampling(self):
        targets = np.array([0, 0, 1, 2, 0, 1, 1, 2, 2])
        predictions = {
            "starter": starter_labels(targets), "good": targets.copy(), "weak": (targets + 1) % 3,
            "mixed": np.array([0, 1, 1, 0, 0, 2, 1, 2, 2]),
        }
        pairs = [{"rust": "good", "golem": "weak"}, {"rust": "mixed", "golem": "good"},
                 {"rust": "mixed", "golem": "starter"}]
        for groups in (None, np.array([11, 11, 11, 2, 2, 2, 2, 53, 53])):
            with self.subTest(groups=groups):
                rng = np.random.default_rng(104729)
                oracle = {driver: [] for driver in benchmark.DRIVERS}
                rust_vs_golem = []
                for _ in range(41):
                    seeds = rng.choice(len(pairs), len(pairs), replace=True)
                    if groups is None:
                        rows = np.concatenate([
                            rng.choice(bucket, len(bucket), replace=True)
                            for bucket in [np.flatnonzero(targets == cls) for cls in sorted(set(targets))]
                        ])
                    else:
                        distinct = sorted(set(groups))
                        rows = np.concatenate([np.flatnonzero(groups == group)
                                               for group in rng.choice(distinct, len(distinct), replace=True)])
                    f1 = {graph: f1_score(targets[rows], pred[rows], average="weighted", zero_division=0)
                          for graph, pred in predictions.items()}
                    for driver in benchmark.DRIVERS:
                        oracle[driver].append(mean(f1[pairs[index][driver]] for index in seeds) - f1["starter"])
                    rust_vs_golem.append(mean(f1[pairs[index]["rust"]] - f1[pairs[index]["golem"]] for index in seeds))
                actual = benchmark.paired_bounds(targets, predictions, "starter", pairs, groups=groups, replicates=41)
                for driver in benchmark.DRIVERS:
                    self.assertAlmostEqual(actual[driver], float(np.quantile(oracle[driver], 0.0125, method="linear")))
                distinct = benchmark.paired_bounds(targets, predictions, "starter", pairs, groups=groups, replicates=41,
                                                   contrasts=benchmark.DISTINCT_CONTRASTS)
                self.assertAlmostEqual(distinct["Rust vs GOLEM"], np.quantile(rust_vs_golem, 0.0125, method="linear"))
                self.assertEqual(distinct["Rust vs starter"], actual["rust"])
                timed = benchmark.paired_bounds(targets, predictions, "starter", pairs, groups=groups, replicates=41,
                                                 contrasts=benchmark.TIMED_CONTRASTS, two_sided=True)
                tail = 0.05 / 12
                for name, effects in zip(benchmark.TIMED_CONTRASTS,
                                         (rust_vs_golem, oracle["rust"], oracle["golem"]), strict=True):
                    np.testing.assert_allclose(timed[name], np.quantile(effects, (tail, 1 - tail), method="linear"))

    def test_adjusted_bounds_require_complete_positive_results_on_both_datasets(self):
        both = {"har": {"rust": 0.1, "golem": 0.2}, "students": {"rust": 0.2, "golem": 0.1}}
        self.assertEqual(benchmark.reliable(both), {"rust": True, "golem": True})
        for result in (0.0, -0.01, None):
            both["students"]["rust"] = result
            self.assertEqual(benchmark.reliable(both), {"rust": False, "golem": True})
        both["students"] = {}
        self.assertEqual(benchmark.reliable(both), {"rust": False, "golem": False})


if __name__ == "__main__":
    unittest.main()
