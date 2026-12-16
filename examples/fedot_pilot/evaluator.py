import hashlib
import importlib
import os
import platform
import random
import subprocess
import sys
import time
from contextlib import contextmanager
from importlib.metadata import distributions
from pathlib import Path

from frozen_data import FrozenSplit

FEDOT_REVISION = "d1875e7a1ba49c94d13c51d97ec78829bf459ca8"
GOLEM_REVISION = "2ee6d82b9e4846598020e39d5f052bef2669a7e7"
OPERATION_GROUPS = (("scaling", "normalization"), ("logit", "knn"))
FIT_SEED = 42
MAX_ATTEMPTS = 12
MAX_STEPS = 5
THREAD_VARS = (
    "OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS", "BLIS_NUM_THREADS",
)


class DeadlineReached(Exception):
    pass


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def verify_checkout(root, revision):
    actual = git(root, "rev-parse", "HEAD")
    if actual != revision:
        raise ValueError(f"{root} revision {actual} differs from {revision}")
    if git(root, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError(f"{root} must be a clean checkout")


def verify_import(name, root):
    source = Path(importlib.import_module(name).__file__).resolve()
    if not source.is_relative_to(Path(root).resolve() / name):
        raise ValueError(f"{name} import {source} is outside the pinned checkout {root}")
    return str(source)


def graph_for(primary, root, root_params=None):
    return {
        "nodes": [{"name": primary, "params": {}}, {"name": root, "params": root_params or {}}],
        "edges": [[0, 1]],
    }


def initial_graphs():
    return [graph_for("scaling", "logit"), graph_for("normalization", "knn")]


class Evaluator:
    def __init__(self, fedot_root, golem_root, cache_path, split_manifest=None, *, branching=False, cv_path=None,
                 journal=None):
        fedot_root, golem_root = Path(fedot_root).resolve(), Path(golem_root).resolve()
        verify_checkout(fedot_root, FEDOT_REVISION)
        verify_checkout(golem_root, GOLEM_REVISION)
        for key in THREAD_VARS:
            os.environ[key] = "1"
        os.environ["CACHE_PATH"] = str(Path(cache_path).resolve())
        os.environ.setdefault("MPLCONFIGDIR", str(Path(cache_path).resolve() / "matplotlib"))
        sys.dont_write_bytecode = True
        sys.path[:0] = [str(fedot_root), str(golem_root)]
        golem_source = verify_import("golem", golem_root)
        fedot_source = verify_import("fedot", fedot_root)

        import numpy as np
        import sklearn
        import torch
        from sklearn.datasets import load_wine
        from sklearn.model_selection import train_test_split

        from fedot.core.backend.backend import Backend
        from fedot.core.composer.metrics import F1
        from fedot.core.repository.tasks import Task, TaskTypesEnum

        if sklearn.__version__ != "1.6.1":
            raise ValueError(f"Expected scikit-learn 1.6.1, got {sklearn.__version__}")
        torch.set_num_threads(1)
        if torch.get_num_interop_threads() != 1:
            torch.set_num_interop_threads(1)
        Backend().set("cpu")
        self.np, self.torch = np, torch
        self.metric, self.task = F1, Task(TaskTypesEnum.classification)
        self.branching = branching
        self.cv = None
        self.journal = journal
        self.frozen = FrozenSplit(split_manifest) if split_manifest is not None else None
        if cv_path is not None and (not branching or self.frozen is None):
            raise ValueError("CV requires a frozen branching development partition")
        if self.frozen is None:
            self.features, self.targets = load_wine(return_X_y=True)
            pool, test = train_test_split(
                np.arange(len(self.targets)), test_size=0.2, random_state=42, stratify=self.targets
            )
            train, validation = train_test_split(
                pool, test_size=0.25, random_state=43, stratify=self.targets[pool]
            )
            splits = {name: sorted(rows.tolist()) for name, rows in (
                ("train", train), ("validation", validation), ("test", test)
            )}
            dataset_hash = hashlib.sha256(self.features.astype("<f8").tobytes())
            dataset_hash.update(self.targets.astype("<i8").tobytes())
            dataset = {
                "dataset": "sklearn.datasets.load_wine",
                "dataset_sha256": dataset_hash.hexdigest(),
                "split_seeds": {"test": 42, "validation": 43},
                "splits": splits,
                "n_rows": len(self.targets),
                "n_features": self.features.shape[1],
                "n_classes": len(np.unique(self.targets)),
            }
        else:
            self.features, self.targets = self.frozen.development()
            dataset = self.frozen.manifest
        self.splits = dataset["splits"]
        self.manifest = {
            **dataset,
            "fedot_revision": FEDOT_REVISION,
            "golem_revision": GOLEM_REVISION,
            "fedot_source": fedot_source,
            "golem_source": golem_source,
            "host": platform.platform(),
            "python": sys.version,
            "python_executable": sys.executable,
            "dependencies": sorted({f"{dist.metadata['Name']}=={dist.version}" for dist in distributions()}),
            "operation_groups": (("scaling", "normalization", "poly_features"), OPERATION_GROUPS[1])
            if branching else OPERATION_GROUPS,
            "starting_graphs": initial_graphs(),
            "model_settings": "pinned operation defaults",
            "fit_seed": FIT_SEED,
            "backend": "cpu",
            "workers": 1,
            "threads": dict.fromkeys(THREAD_VARS, 1) | {"torch": 1, "torch_interop": 1},
            "max_attempts": 60 if branching else MAX_ATTEMPTS,
            "max_steps": 9 if branching else MAX_STEPS,
        }
        if cv_path is not None:
            from cv_data import FIT_BUDGET, cv_folds, row_hash
            from threadpoolctl import threadpool_info

            if any(pool["num_threads"] != 1 for pool in threadpool_info()):
                raise ValueError("The CV evaluator requires single-thread model libraries")
            self.cv = cv_folds(self.frozen, cv_path)
            if dataset.get("mode") == "fixed_time":
                self.manifest.pop("max_attempts")
                self.manifest.pop("max_steps")
            else:
                self.manifest["fit_budget"] = FIT_BUDGET
            self.manifest["cv_folds"] = [
                {"fold": k, "fit_rows_sha256": row_hash(train), "score_rows_sha256": row_hash(score),
                 "score_rows": score}
                for k, (train, score) in enumerate(self.cv)
            ]
        if journal is not None and (self.cv is None or dataset.get("mode") != "fixed_time"):
            raise ValueError("Timed evaluation requires the fixed-time CV suite")

    def restore(self, graph):
        from fedot.core.pipelines.adapters import PipelineAdapter
        from fedot.core.pipelines.verification import verify_pipeline
        from golem.core.optimisers.graph import OptGraph, OptNode

        nodes, edges = graph["nodes"], graph["edges"]
        if self.branching:
            from dag_evaluator import verify_branching_shape

            verify_branching_shape(nodes, edges)
        elif len(nodes) != 2 or len(edges) != 1 or sorted(edges[0]) != [0, 1]:
            raise ValueError("Expected two pipeline nodes and one parent-to-child edge")
        opt_nodes = [OptNode({"name": node["name"], "params": dict(node["params"])}) for node in nodes]
        for parent, child in edges:
            opt_nodes[child].nodes_from.append(opt_nodes[parent])
        pipeline = PipelineAdapter().restore(OptGraph(opt_nodes))
        if not verify_pipeline(pipeline, task_type=self.task.task_type, raise_on_failure=True):
            raise ValueError("FEDOT rejected the pipeline")
        if not self.branching and (
            pipeline.root_node.nodes_from[0].name not in OPERATION_GROUPS[0]
            or pipeline.root_node.name not in OPERATION_GROUPS[1]
        ):
            raise ValueError("Pipeline operation is outside the pilot search space")
        pipeline.replace_n_jobs_in_nodes(1)
        return pipeline

    def inputs(self, rows, with_targets):
        features = self.features[rows]
        if self.frozen is not None and not self.np.isfinite(features).all():
            raise ValueError("Frozen holdout rows are unavailable to development inputs")
        return self.input_data(rows, features, self.targets[rows] if with_targets else None)

    def input_data(self, rows, features, targets):
        from fedot.core.data.input_data.data import InputData
        from fedot.core.repository.dataset_types import DataTypesEnum

        return InputData(
            idx=self.np.asarray(rows), features=features,
            target=targets.reshape(-1, 1) if targets is not None else None,
            task=self.task, data_type=DataTypesEnum.table,
        )

    @contextmanager
    def fit_rng(self):
        from golem.utilities.random import RandomStateHandler

        rng = random.getstate(), self.np.random.get_state(), self.torch.random.get_rng_state()
        model_seed = RandomStateHandler.MODEL_FITTING_SEED
        try:
            RandomStateHandler.MODEL_FITTING_SEED = FIT_SEED
            random.seed(FIT_SEED)
            self.np.random.seed(FIT_SEED)
            self.torch.random.default_generator.manual_seed(FIT_SEED)
            yield
        finally:
            RandomStateHandler.MODEL_FITTING_SEED = model_seed
            random.setstate(rng[0])
            self.np.random.set_state(rng[1])
            self.torch.random.set_rng_state(rng[2])

    def measure(self, data, targets, labels):
        from dataclasses import replace

        from cv_data import BLOCKED_PROMOTIONS_MODE
        from fedot.core.data.tensor_data.tensor_data import TensorData
        from fedot.core.repository.dataset_types import DataTypesEnum

        reference = TensorData(
            features=self.torch.as_tensor(data.features),
            target=self.torch.as_tensor(targets),
            idx=data.idx, task=self.task, data_type=DataTypesEnum.tabular,
        )
        predicted = replace(reference, target=None, predict=self.torch.as_tensor(labels))
        if self.manifest.get("suite_profile") == BLOCKED_PROMOTIONS_MODE and self.manifest["n_classes"] == 2:
            # FEDOT's binary default scores one class, while this protocol weights both.
            fitness = -self.metric._multiclass_f1(reference.target.reshape(-1), predicted.predict.reshape(-1), "weighted")
        else:
            fitness = float(self.metric.metric(reference, predicted))
        if not -1.0 <= fitness <= 0.0:
            raise ValueError(f"FEDOT returned invalid fitness {fitness}")
        return fitness

    def check_deadline(self):
        if self.journal is not None and not self.journal.before_deadline():
            raise DeadlineReached()

    def evaluate(self, individual_id, graph, *, refit=False, capture_graph=False, row_fault=None):
        if self.cv is not None:
            if refit:
                raise ValueError("CV evaluation is development-only")
            self.check_deadline()
            return self.evaluate_cv(individual_id, graph, capture_graph, row_fault)
        train, score = self.splits["train"], self.splits["validation"]
        if refit:
            train = sorted(train + score)
            score = self.splits["test"]
        return self.evaluate_partition(individual_id, graph, train, score, refit=refit,
                                       capture_graph=capture_graph, row_fault=row_fault)

    def evaluate_cv(self, individual_id, graph, capture_graph, row_fault):
        labels = self.np.empty(len(self.targets), dtype=int)
        slots = []
        result = {"id": individual_id, "charged_slots": len(self.cv), "folds": slots}
        started = time.perf_counter()
        for expected, (train, score) in zip(self.manifest["cv_folds"], self.cv, strict=True):
            slot = {key: value for key, value in expected.items() if key != "score_rows"}
            slots.append(slot)
            if "error" in result:
                slot.update(status="skipped", root_fit_invoked=False, node_fits=0,
                            fit_seconds=0.0, score_seconds=0.0)
                continue
            fold = expected["fold"]
            if self.journal is not None and self.journal.emit(
                    "fold_start", id=individual_id, fold=fold, only_before_deadline=True) is None:
                raise DeadlineReached()
            part = self.evaluate_partition(individual_id, graph, train, score, capture_graph=capture_graph,
                                           row_fault=row_fault, compact=True, fold=fold)
            part.pop("id")
            slot.update(part)
            if "error" in part:
                slot["status"] = "failed"
                result["error"] = part["error"]
            else:
                slot["status"] = "scored"
                labels[score] = part["labels"]
        if "error" not in result:
            dev = self.splits["development"]
            try:
                pooled = self.measure(self.inputs(dev, False), self.targets[dev], labels[dev])
                if not -1.0 <= pooled <= 0.0:
                    raise ValueError("Non-finite or out-of-range pooled fitness")
                result["fitness"] = pooled
            except Exception as exc:
                result["error"] = {"stage": "score", "message": f"{type(exc).__name__}: {exc}"}
        for key in ("fit_seconds", "score_seconds", "node_fits"):
            result[key] = sum(slot[key] for slot in slots)
        result["evaluation_other_seconds"] = max(
            0.0, time.perf_counter() - started - result["fit_seconds"] - result["score_seconds"]
        )
        return result

    def evaluate_partition(self, individual_id, graph, train, score, *, refit=False, capture_graph=False,
                           row_fault=None, compact=False, fold=None):
        from dag_evaluator import DagExecution

        result = {
            "id": individual_id, "fit_started": False, "fit_completed": False,
            "fit_rows": [], "score_rows": [], "fit_seconds": 0.0, "score_seconds": 0.0,
        }
        started = time.perf_counter()
        stage, phase_started = "validation", started
        execution = None
        try:
            with self.fit_rng():
                if self.branching and refit:
                    raise ValueError("Branching evaluation is development-only")
                pipeline = self.restore(graph)
                execution = DagExecution(
                    pipeline, trace=capture_graph and self.branching, row_fault=row_fault,
                    before_fit=self.check_deadline if self.journal is not None else None,
                )
                if capture_graph and not self.branching:
                    supplied = {node["name"]: node["params"] for node in graph["nodes"]}
                    result["restored_graph"] = {
                        "nodes": [{"name": node.name, "params": {
                            key: node.parameters[key] for key in supplied[node.name]
                        }} for node in (pipeline.root_node.nodes_from[0], pipeline.root_node)],
                        "edges": [[0, 1]],
                    }
                training = self.inputs(train, True)
                stage, phase_started = "fit", time.perf_counter()
                result.update(fit_started=True, fit_rows=train)
                execution.execute(training, fitting=True)
                result.update(fit_completed=True, fit_seconds=time.perf_counter() - phase_started)
                stage, phase_started = "score", time.perf_counter()
                result["score_rows"] = score
                holdout_targets = None
                if refit and self.frozen is not None:
                    result["holdout_opened_unix_ns"] = time.time_ns()
                    holdout_features, holdout_targets = self.frozen.partition("test")
                    prediction_data = self.input_data(score, holdout_features, None)
                else:
                    prediction_data = self.inputs(score, False)
                output = execution.execute(prediction_data, fitting=False)
                raw_labels = output.predict.reshape(-1)
                if compact and (len(raw_labels) != len(score)
                                or not self.np.isin(raw_labels, self.np.arange(self.manifest["n_classes"])).all()):
                    raise ValueError("Invalid CV prediction labels")
                labels = [int(label) for label in raw_labels]
                fitness = self.measure(
                    prediction_data, self.targets[score] if holdout_targets is None else holdout_targets, labels,
                )
                if compact:
                    if not -1.0 <= fitness <= 0.0:
                        raise ValueError("Non-finite or out-of-range fold fitness")
                    result["labels"] = labels
                else:
                    result["predictions"] = [
                        {"row_id": row, "label": label} for row, label in zip(score, labels, strict=True)
                    ]
                result["test_f1" if refit else "fitness"] = -fitness if refit else fitness
        except DeadlineReached:
            raise
        except Exception as exc:
            result["error"] = {"stage": stage, "message": f"{type(exc).__name__}: {exc}"}
        finally:
            if stage != "validation":
                result[f"{stage}_seconds"] = time.perf_counter() - phase_started
            result["evaluation_other_seconds"] = max(
                0.0, time.perf_counter() - started - result["fit_seconds"] - result["score_seconds"]
            )
            if execution is not None:
                result.update(node_fits=execution.node_fits, node_predictions=execution.node_predictions)
                if self.branching and capture_graph:
                    result.update(root_matrices=execution.root_matrices, shuffled_inputs=execution.shuffled_inputs)
            if compact:
                result.pop("fit_rows")
                result.pop("score_rows")
                result["root_fit_invoked"] = execution is not None and execution.root_fit_invoked
                result.setdefault("node_fits", 0)
                if self.journal is not None:
                    self.journal.emit("fold_end", id=individual_id, fold=fold, **{
                        key: result[key] for key in ("root_fit_invoked", "node_fits", "fit_seconds", "score_seconds")
                    })
        return result
