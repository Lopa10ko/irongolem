#!/usr/bin/env python3
"""Matched custom-graph evolution bench for legacy GOLEM.

Mirrors benchmarks/bench_custom.rs and GOLEM/test/unit/test_custom.py.
Writes the same JSON schema so reports can be compared with:

    cargo run -p irongolem-bench --release -- --compare \\
        benchmarks/results/python_custom.json benchmarks/results/rust_custom.json
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import platform
import statistics
import subprocess
import sys
import time
from copy import deepcopy
from datetime import timedelta
from importlib.metadata import distributions
from pathlib import Path

SCHEMA = "irongolem.bench.custom.v1"
CORE_SCHEMA = "irongolem.bench.core.v1"
CORE_GOLEM_REVISION = "2ee6d82b9e4846598020e39d5f052bef2669a7e7"
REPO_ROOT = Path(__file__).resolve().parents[1]
GOLEM_ROOT = REPO_ROOT / "GOLEM"


def _ensure_golem_on_path() -> None:
    if str(GOLEM_ROOT) not in sys.path:
        sys.path.insert(0, str(GOLEM_ROOT))


def mean(xs):
    return statistics.fmean(xs) if xs else None


def stddev(xs):
    if not xs:
        return None
    if len(xs) < 2:
        return 0.0
    return statistics.stdev(xs)


def summarise(trials):
    ok = [t for t in trials if t.get("evaluated_ok")]
    walls = [t["wall_seconds"] for t in ok]
    fits = [t["best_fitness"][0] for t in ok if t.get("best_fitness")]
    sizes = [float(t["best_graph_size"]) for t in ok]
    return {
        "n_trials": len(trials),
        "n_ok": len(ok),
        "mean_wall_seconds": mean(walls),
        "std_wall_seconds": stddev(walls),
        "mean_best_fitness": mean(fits),
        "std_best_fitness": stddev(fits),
        "mean_best_graph_size": mean(sizes),
        "std_best_graph_size": stddev(sizes),
    }


def run_trial(params, seed: int):
    _ensure_golem_on_path()
    try:
        from golem.core.adapter import DirectAdapter
        from golem.core.dag.verification_rules import has_no_self_cycled_nodes
        from golem.core.optimisers.genetic.gp_optimizer import EvoGraphOptimizer
        from golem.core.optimisers.genetic.gp_params import GPAlgorithmParameters
        from golem.core.optimisers.genetic.operators.base_mutations import MutationTypesEnum
        from golem.core.optimisers.genetic.operators.regularization import RegularizationTypesEnum
        from golem.core.optimisers.initial_graphs_generator import InitialPopulationGenerator
        from golem.core.optimisers.objective.objective import Objective
        from golem.core.optimisers.objective.objective_eval import ObjectiveEvaluate
        from golem.core.optimisers.opt_node_factory import DefaultOptNodeFactory
        from golem.core.optimisers.optimization_parameters import GraphRequirements
        from golem.core.optimisers.optimizer import GraphGenerationParams
        from golem.utilities.utilities import set_random_seed
        from test.unit.test_custom import CustomModel, CustomNode, custom_metric
        from test.unit.utils import graph_fifth, graph_first, graph_fourth, graph_second, graph_third
    except ImportError as exc:
        return {
            "seed": seed,
            "wall_seconds": 0.0,
            "generations": 0,
            "best_fitness": [],
            "best_graph_size": 0,
            "evaluated_ok": False,
            "error": (
                f"{exc}. Install GOLEM and deps from the repo root: "
                f'pip install -e "{GOLEM_ROOT}"'
            ),
        }

    set_random_seed(seed)

    requirements = GraphRequirements(
        num_of_generations=params["num_of_generations"],
        show_progress=False,
        n_jobs=params["n_jobs"],
        keep_history=True,
        early_stopping_iterations=max(params["num_of_generations"] * 10, 1000),
        early_stopping_timeout=1e9,
        timeout=(
            timedelta(seconds=params["timeout_seconds"])
            if params.get("timeout_seconds")
            else None
        ),
        parallelization_mode="sequential" if params["n_jobs"] == 1 else "populational",
        history_dir=None,
    )

    optimiser_parameters = GPAlgorithmParameters(
        pop_size=params["pop_size"],
        mutation_types=[
            MutationTypesEnum.simple,
            MutationTypesEnum.reduce,
            MutationTypesEnum.growth,
            MutationTypesEnum.local_growth,
        ],
        regularization_type=RegularizationTypesEnum.none,
    )
    optimiser_parameters.seed = seed

    graph_generation_params = GraphGenerationParams(
        adapter=DirectAdapter(base_graph_class=CustomModel, base_node_class=CustomNode),
        rules_for_constraint=[has_no_self_cycled_nodes],
        node_factory=DefaultOptNodeFactory(available_node_types=["A", "B", "C", "D"]),
    )

    objective = Objective({"custom": custom_metric})
    initial_graphs = [
        graph_first(),
        graph_second(),
        graph_third(),
        graph_fourth(),
        graph_fifth(),
    ]
    init_population = InitialPopulationGenerator(
        optimiser_parameters.pop_size,
        graph_generation_params,
        requirements,
    ).with_initial_graphs(initial_graphs)()

    optimiser = EvoGraphOptimizer(
        graph_generation_params=graph_generation_params,
        objective=objective,
        graph_optimizer_params=optimiser_parameters,
        requirements=requirements,
        initial_graphs=init_population,
    )
    objective_eval = ObjectiveEvaluate(objective)

    started = time.perf_counter()
    try:
        optimized_graphs = optimiser.optimise(objective_eval)
        wall_seconds = time.perf_counter() - started
        best = optimiser.generations.best_individuals
        if best:
            fitness_values = list(best[0].fitness.values)
            graph_size = best[0].graph.length
        elif optimized_graphs:
            restored = optimiser.graph_generation_params.adapter.restore(optimized_graphs[0])
            fitness_values = []
            graph_size = restored.length
        else:
            fitness_values = []
            graph_size = 0
        return {
            "seed": seed,
            "wall_seconds": wall_seconds,
            "generations": optimiser.current_generation_num,
            "best_fitness": fitness_values,
            "best_graph_size": int(graph_size),
            "evaluated_ok": bool(optimized_graphs),
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001 — bench must record failures
        return {
            "seed": seed,
            "wall_seconds": time.perf_counter() - started,
            "generations": getattr(optimiser, "current_generation_num", 0),
            "best_fitness": [],
            "best_graph_size": 0,
            "evaluated_ok": False,
            "error": str(exc),
        }


def fmt_opt(v):
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "n/a"
    return f"{v:.4f}"


def compare_reports(left_path: Path, right_path: Path) -> None:
    left = json.loads(left_path.read_text())
    right = json.loads(right_path.read_text())
    print(f"{'metric':<22} {left['implementation']:>16} {right['implementation']:>16}")
    print("-" * 56)
    left_ok = f"{left['summary']['n_ok']}/{left['summary']['n_trials']}"
    right_ok = f"{right['summary']['n_ok']}/{right['summary']['n_trials']}"
    print(f"{'ok trials':<22} {left_ok:>16} {right_ok:>16}")
    for key, label in [
        ("mean_wall_seconds", "mean wall s"),
        ("std_wall_seconds", "std wall s"),
        ("mean_best_fitness", "mean best fitness"),
        ("std_best_fitness", "std best fitness"),
        ("mean_best_graph_size", "mean graph size"),
    ]:
        print(
            f"{label:<22} {fmt_opt(left['summary'].get(key)):>16} "
            f"{fmt_opt(right['summary'].get(key)):>16}"
        )
    a = left["summary"].get("mean_wall_seconds")
    b = right["summary"].get("mean_wall_seconds")
    if a and b and a > 0 and b > 0:
        if a < b:
            faster, slower, speedup = left["implementation"], right["implementation"], b / a
        else:
            faster, slower, speedup = right["implementation"], left["implementation"], a / b
        print()
        print(f"{faster} wall-clock is {speedup:.2f}× {slower} (equal generation budget).")
    print()
    print("Lower fitness is better (metric is -graph_length). Seeds and operators match; RNGs do not.")


def command(*args):
    return subprocess.check_output(args, text=True).strip()


def build_core_graph(spec, graph_type, node_type):
    nodes = [node_type(deepcopy(content)) for content in spec["nodes"]]
    for parent, child in spec["edges"]:
        nodes[child].nodes_from.append(nodes[parent])
    return graph_type(nodes), nodes


def run_core_trace(fixture, seed, build_graph, objective, verifier, reconnect_type, node_type):
    started = time.perf_counter()
    evaluator_seconds = 0.0
    observed = []
    starting = {case["label"]: case for case in fixture["starting_graphs"]}
    cases = [(case, None) for case in starting.values()]
    cases.extend((starting[edit["input"]], edit) for edit in fixture["edits"])
    for case, edit in cases:
        graph, nodes = build_graph(case)
        expected = case if edit is None else edit["expected"]
        label = case["label"] if edit is None else edit["label"]
        if edit is not None:
            index = edit["node"]
            if edit["operation"] == "update_node":
                replacement = node_type(deepcopy(edit["replacement"]))
                graph.update_node(nodes[index], replacement)
                nodes[index] = replacement
            elif edit["operation"] == "delete_node":
                graph.delete_node(nodes[index], reconnect_type[edit["reconnect"]])
                nodes.pop(index)
            else:
                raise ValueError(f"Unknown fixture edit {edit['operation']}")
        positions = {id(node): index for index, node in enumerate(nodes)}
        if set(positions) != {id(node) for node in graph.nodes}:
            raise ValueError(f"Node identities differ for {label}")
        valid = verifier(graph)
        evaluation_start = time.perf_counter()
        fitness = objective(graph).value
        evaluator_seconds += time.perf_counter() - evaluation_start
        actual = {
            "nodes": [node.content for node in nodes],
            "edges": sorted([positions[id(a)], positions[id(b)]] for a, b in graph.get_edges()),
            "fitness": fitness,
            "valid": valid,
        }
        expected_graph = {key: expected[key] for key in ("nodes", "edges", "fitness")}
        expected_graph["edges"] = sorted(expected_graph["edges"])
        expected_graph["valid"] = expected.get("valid", True)
        if actual != expected_graph:
            raise ValueError(f"Reference trace differs for {label}: {actual}")
        observed.append({"label": label, **actual})
    best = min((entry for entry in observed if entry["valid"]), key=lambda entry: entry["fitness"])
    if {key: best[key] for key in ("label", "fitness")} != fixture["expected_trace_best"]:
        raise ValueError("Reference trace did not find the expected best graph")
    return {
        "seed": seed, "attempted": len(observed), "successful": len(observed),
        "failed": 0, "reused": 0, "evolution_steps": 0,
        "best_fitness": best["fitness"], "stop_reason": "trace_complete",
        "objective_calls": len(observed), "wall_seconds": time.perf_counter() - started,
        "evaluator_seconds": evaluator_seconds, "observed": observed, "error": None,
    }


def run_core_search(args, fixture, seed, build_graph, objective):
    from golem.core.optimisers.genetic.evaluation import SequentialDispatcher
    from golem.core.optimisers.genetic.gp_optimizer import EvoGraphOptimizer
    from golem.core.optimisers.genetic.gp_params import GPAlgorithmParameters
    from golem.core.optimisers.genetic.operators.base_mutations import MutationTypesEnum
    from golem.core.optimisers.genetic.operators.crossover import CrossoverTypesEnum
    from golem.core.optimisers.genetic.operators.elitism import ElitismTypesEnum
    from golem.core.optimisers.optimization_parameters import GraphRequirements
    from golem.core.optimisers.optimizer import GraphGenerationParams

    class BudgetedDispatcher(SequentialDispatcher):
        attempted = 0
        reused = 0
        evaluator_seconds = 0.0

        def evaluate_population(self, individuals):
            unevaluated, scored = self.split_individuals_to_evaluate(individuals)
            pending = unevaluated[:args.max_evaluations - self.attempted]
            self.attempted += len(pending)
            self.reused += len(scored)
            return super().evaluate_population(pending + scored)

    class CountedOptimizer(EvoGraphOptimizer):
        evolution_steps = 0

        def _evolve_population(self, evaluator):
            self.evolution_steps += 1
            return super()._evolve_population(evaluator)

    calls = successful = 0
    best_fitness = None

    def measured_objective(graph):
        nonlocal calls, successful, best_fitness
        calls += 1
        start = time.perf_counter()
        try:
            fitness = objective(graph)
            if fitness.valid and math.isfinite(fitness.value):
                successful += 1
                if best_fitness is None or fitness.value < best_fitness:
                    best_fitness = fitness.value
            return fitness
        finally:
            dispatcher.evaluator_seconds += time.perf_counter() - start

    params = GPAlgorithmParameters(
        pop_size=args.pop_size, max_pop_size=args.pop_size,
        mutation_types=(MutationTypesEnum.single_change,), mutation_prob=1.0,
        crossover_types=(CrossoverTypesEnum.none,), crossover_prob=0.0,
        elitism_type=ElitismTypesEnum.none, variable_mutation_num=False,
    )
    params.seed = seed
    params.structural_diversity_frequency_check = -1
    requirements = GraphRequirements(
        num_of_generations=args.generations, n_jobs=1, parallelization_mode="sequential",
        timeout=None, early_stopping_iterations=args.generations + 1,
        show_progress=False, keep_history=True, history_dir=None,
    )
    generation_params = GraphGenerationParams(available_node_types=fixture["operations"])
    dispatcher = BudgetedDispatcher(generation_params.adapter, n_jobs=1)
    optimizer = None
    error = None
    started = time.perf_counter()
    try:
        optimizer = CountedOptimizer(
            objective, [build_graph(case)[0] for case in fixture["starting_graphs"]],
            requirements, generation_params, params,
        )
        # Preserve GOLEM's normal cleanup while applying the budget before dispatch.
        dispatcher._cleanup = optimizer.eval_dispatcher._cleanup
        optimizer.eval_dispatcher = dispatcher
        optimizer.stop_optimization.add_condition(
            lambda: dispatcher.attempted >= args.max_evaluations, "Evaluation budget reached"
        )
        optimizer.optimise(measured_objective)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    wall = time.perf_counter() - started
    steps = optimizer.evolution_steps if optimizer is not None else 0
    if calls != dispatcher.attempted or dispatcher.attempted > args.max_evaluations:
        error = f"Budget accounting mismatch: submitted={dispatcher.attempted}, called={calls}"
    if error:
        stop = "error"
    elif dispatcher.attempted == args.max_evaluations:
        stop = "evaluation_limit"
    elif best_fitness is None:
        stop = "no_scored_parents"
    elif steps == args.generations:
        stop = "generation_limit"
    else:
        stop = "optimizer_stopped"
    return {
        "seed": seed, "attempted": dispatcher.attempted,
        "successful": successful, "failed": dispatcher.attempted - successful,
        "reused": dispatcher.reused, "evolution_steps": steps,
        "best_fitness": best_fitness, "stop_reason": stop, "objective_calls": calls,
        "wall_seconds": wall, "evaluator_seconds": dispatcher.evaluator_seconds,
        "error": error,
    }


def core_report(args):
    reference = args.golem_root.resolve()
    revision = command("git", "-C", str(reference), "rev-parse", "HEAD")
    if revision != CORE_GOLEM_REVISION or command("git", "-C", str(reference), "status", "--porcelain"):
        raise ValueError(f"The core benchmark requires a clean GOLEM checkout at {CORE_GOLEM_REVISION}")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(reference))

    import golem
    from golem.core.dag.graph import ReconnectType
    from golem.core.dag.graph_verifier import GraphVerifier
    from golem.core.dag.verification_rules import DEFAULT_DAG_RULES
    from golem.core.log import Log
    from golem.core.optimisers.graph import OptGraph, OptNode
    from golem.core.optimisers.objective import Objective
    from golem.version import __version__

    if not Path(golem.__file__).resolve().is_relative_to(reference):
        raise ValueError("GOLEM was imported from a different checkout")
    fixture_path = REPO_ROOT / "benchmarks/001-core-graph-search/data/core_graph_search.json"
    fixture = json.loads(fixture_path.read_text())
    if (args.pop_size != len(fixture["starting_graphs"]) or args.n_jobs != 1
            or args.trials < 1 or args.generations < 0 or args.max_evaluations < 0
            or args.seed_start < 0 or args.seed_start + args.trials - 1 > 2**32 - 1
            or args.timeout_seconds != 0):
        raise ValueError("Use the fixture population, one worker, valid limits and 32-bit seeds")
    Log().reset_logging_level(logging.ERROR)
    target = fixture["target_operation"]
    objective = Objective({"different_operations": lambda graph: sum(node.name != target for node in graph.nodes)})
    verifier = GraphVerifier(DEFAULT_DAG_RULES)

    def build_graph(case):
        return build_core_graph(case, OptGraph, OptNode)

    trials = []
    for seed in range(args.seed_start, args.seed_start + args.trials):
        if args.mode == "core-trace":
            trial = run_core_trace(fixture, seed, build_graph, objective, verifier, ReconnectType, OptNode)
        else:
            trial = run_core_search(args, fixture, seed, build_graph, objective)
        trials.append(trial)

    return {
        "schema": CORE_SCHEMA, "mode": args.mode, "implementation": "python",
        "environment": {
            "host": command("hostname"), "os": platform.system(), "machine": command("uname", "-m"),
            "revision": revision, "working_tree": "clean", "golem_version": __version__,
            "python": platform.python_version(),
            "packages": {dist.metadata["Name"]: dist.version for dist in distributions()
                         if dist.metadata.get("Name") and dist.version},
        },
        "config": {
            "fixture_fingerprint": command("git", "hash-object", str(fixture_path)),
            "fixture_reference": fixture["reference"]["revision"],
            "pop_size": args.pop_size, "n_jobs": args.n_jobs,
            "generations": args.generations if args.mode == "core-search" else None,
            "max_evaluations": args.max_evaluations if args.mode == "core-search" else None,
            "operations": fixture["operations"], "target_operation": target,
            "policy": "fixed_graph_checks" if args.mode == "core-trace" else
            "GOLEM selection, generational inheritance, reproduction retries, single-node mutation",
        },
        "trials": trials,
    }


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=5)
    parser.add_argument("--mode", choices=("custom", "core-trace", "core-search"), default="custom")
    parser.add_argument("--golem-root", type=Path, default=GOLEM_ROOT)
    parser.add_argument("--max-evaluations", type=int, default=80)
    parser.add_argument("--generations", type=int, default=10)
    parser.add_argument("--pop-size", type=int, default=5)
    parser.add_argument("--n-jobs", type=int, default=1)
    parser.add_argument("--timeout-seconds", type=float, default=0.0)
    parser.add_argument("--seed-start", type=int, default=1)
    parser.add_argument(
        "--output",
        type=Path,
    )
    parser.add_argument("--compare", nargs=2, metavar=("A.json", "B.json"))
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.output is None:
        filename = "python_custom.json" if args.mode == "custom" else f"{args.mode}-python.json"
        args.output = Path("benchmarks/results") / filename
    if args.compare:
        compare_reports(Path(args.compare[0]), Path(args.compare[1]))
        return 0

    if args.mode != "custom":
        try:
            report = core_report(args)
        except (ValueError, ImportError, OSError, subprocess.CalledProcessError) as exc:
            print(exc, file=sys.stderr)
            return 1
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
        print(f"wrote {args.output}", file=sys.stderr)
        return 0

    if not GOLEM_ROOT.exists():
        print(
            f"GOLEM checkout not found at {GOLEM_ROOT}. "
            "Clone it with: git clone https://github.com/aimclub/GOLEM.git GOLEM",
            file=sys.stderr,
        )
        return 1

    _ensure_golem_on_path()
    try:
        import golem  # noqa: F401
        import networkx  # noqa: F401
    except ImportError as exc:
        print(
            f"Cannot import GOLEM ({exc}). From the repo root run:\n"
            f'  pip install -e "{GOLEM_ROOT}"',
            file=sys.stderr,
        )
        return 1

    params = {
        "pop_size": args.pop_size,
        "num_of_generations": args.generations,
        "n_jobs": args.n_jobs,
        "timeout_seconds": args.timeout_seconds if args.timeout_seconds > 0 else None,
        "seed_start": args.seed_start,
    }

    trials = []
    for k in range(args.trials):
        seed = args.seed_start + k
        print(f"golem trial {k + 1}/{args.trials} seed={seed}", file=sys.stderr)
        result = run_trial(params, seed)
        print(
            f"  wall={result['wall_seconds']:.3f}s gens={result['generations']} "
            f"fitness={result['best_fitness']} size={result['best_graph_size']} "
            f"ok={result['evaluated_ok']}",
            file=sys.stderr,
        )
        trials.append(result)

    report = {
        "schema": SCHEMA,
        "implementation": "python",
        "problem": "custom_graph",
        "params": params,
        "trials": trials,
        "summary": summarise(trials),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"wrote {args.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
