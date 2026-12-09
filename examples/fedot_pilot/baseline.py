import argparse
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path
from random import choice

from evaluator import Evaluator, MAX_ATTEMPTS, MAX_STEPS, OPERATION_GROUPS, git, initial_graphs
from graph_catalogue import EDIT_FAMILIES, canonical_id, compact_json, parse_catalogue

BRANCHING_MAX_ATTEMPTS = 60
BRANCHING_MAX_STEPS = 9


def graph_record(graph):
    indices = {node.uid: i for i, node in enumerate(graph.nodes)}
    return {
        "nodes": [
            {"name": node.name, "params": dict(node.content.get("params", {}))}
            for node in graph.nodes
        ],
        "edges": [
            [indices[parent.uid], i]
            for i, node in enumerate(graph.nodes) for parent in node.nodes_from
        ],
    }


def opt_graph(record):
    from golem.core.optimisers.graph import OptGraph, OptNode

    nodes = [OptNode({"name": node["name"], "params": dict(node["params"])}) for node in record["nodes"]]
    for parent, child in record["edges"]:
        nodes[child].nodes_from.append(nodes[parent])
    return OptGraph(nodes)


def error_message(exc):
    return f"{type(exc).__name__}: {exc}"


def run_search(evaluator, seed, *, max_attempts=None, max_steps=None,
               catalogue=None, catalogue_sha256=None):
    loading = time.perf_counter()
    from golem.core.optimisers.genetic.evaluation import SequentialDispatcher
    from golem.core.optimisers.genetic.gp_optimizer import EvoGraphOptimizer
    from golem.core.optimisers.genetic.gp_params import GPAlgorithmParameters
    from golem.core.optimisers.genetic.operators.base_mutations import MutationTypesEnum
    from golem.core.optimisers.genetic.operators.crossover import CrossoverTypesEnum
    from golem.core.optimisers.genetic.operators.elitism import ElitismTypesEnum
    from golem.core.optimisers.genetic.operators.inheritance import GeneticSchemeTypesEnum
    from golem.core.optimisers.genetic.operators.selection import SelectionTypesEnum
    from golem.core.optimisers.graph import OptNode
    from golem.core.optimisers.objective import Objective
    from golem.core.optimisers.opt_node_factory import DefaultOptNodeFactory
    from golem.core.optimisers.optimization_parameters import GraphRequirements
    from golem.core.optimisers.optimizer import EmptyProgressBar, GraphGenerationParams
    from golem.core.optimisers.populational_optimizer import EvaluationAttemptsError

    search_started_unix_ns = time.time_ns()
    started = time.perf_counter()
    evolution_steps = 0
    stop_detail = None
    rejected = []
    branching = catalogue is not None
    folds = evaluator.manifest.get("cv_folds")
    if folds:
        fit_cap = evaluator.manifest["fit_budget"] // len(folds)
        max_attempts = min(fit_cap, max_attempts) if max_attempts is not None else fit_cap
    if max_attempts is None:
        max_attempts = BRANCHING_MAX_ATTEMPTS if branching else MAX_ATTEMPTS
    if max_steps is None:
        max_steps = BRANCHING_MAX_STEPS if branching else MAX_STEPS

    class GroupedNodeFactory(DefaultOptNodeFactory):
        def exchange_node(self, node):
            for group in OPERATION_GROUPS:
                if node.name in group:
                    replacement = choice([name for name in group if name != node.name])
                    return OptNode({"name": replacement})
            return None

    class QuietProgress(EmptyProgressBar):
        def __exit__(self, *exc):
            # The pinned no-op bar suppresses exceptions raised by the search loop.
            return False

    class CountedOptimizer(EvoGraphOptimizer):
        @property
        def _progressbar(self):
            return QuietProgress()

        def _evolve_population(self, evaluate):
            nonlocal evolution_steps, stop_detail
            evolution_steps += 1
            try:
                return super()._evolve_population(evaluate)
            except EvaluationAttemptsError as exc:
                stop_detail = error_message(exc)
                raise

    class BudgetedDispatcher(SequentialDispatcher):
        def __init__(self, adapter):
            super().__init__(adapter, n_jobs=1)
            self.ids = {}
            self.outcomes = []
            self.batches = []
            self.reused = 0
            self.unknown_result_ids = []
            self.dispatcher_seconds = self.worker_seconds = 0.0
            self.interruption = None

        def evaluate_population(self, individuals):
            if branching and self.interruption:
                raise RuntimeError(self.interruption)
            dispatch_started = time.perf_counter()
            worker_before = self.worker_seconds
            unevaluated, scored = self.split_individuals_to_evaluate(individuals)
            pending = []
            # A failed UID has invalid fitness but has already consumed its only attempt.
            for individual in unevaluated:
                if len(self.ids) >= max_attempts:
                    break
                if individual.uid not in self.ids:
                    attempt_id = len(self.ids)
                    graph = graph_record(individual.graph)
                    record = {"id": attempt_id, "graph": graph}
                    if branching:
                        graph_id = canonical_id(graph)
                        record.update(
                            graph_id=graph_id, graph=catalogue["graphs"][graph_id],
                            edit=getattr(individual.graph, "benchmark_edit", None),
                        )
                    self.outcomes.append(record)
                    self.ids[individual.uid] = attempt_id
                    pending.append(individual)
            self.reused += len(scored)
            try:
                return super().evaluate_population(pending + scored)
            except (Exception, KeyboardInterrupt) as exc:
                self.interruption = error_message(exc)
                raise
            finally:
                completed = time.perf_counter()
                wall = completed - dispatch_started
                batch_ids = []
                for individual in pending:
                    attempt_id = self.ids[individual.uid]
                    batch_ids.append(attempt_id)
                    record = self.outcomes[attempt_id]
                    if "fitness" not in record and "error" not in record:
                        self.interruption = self.interruption or "GOLEM dispatcher returned no outcome"
                        record.update({
                            "error": {"stage": "dispatch", "message": self.interruption},
                            "fit_started": None, "fit_completed": None, "fit_rows": [], "score_rows": [],
                        })
                    if folds and "folds" not in record:
                        record.update(charged_slots=len(folds), folds=[
                            {"fold": expected["fold"], "status": "interrupted", "root_fit_invoked": None}
                            for expected in folds
                        ])
                    record.update(
                        generation=evolution_steps, elapsed_search_seconds=completed - started,
                        parent_ids=[self.ids[parent.uid] for parent in individual.parents
                                    if parent.uid in self.ids],
                    )
                if batch_ids:
                    self.batches.append({
                        "ids": batch_ids, "elapsed_search_seconds": completed - started,
                        "round_trip_seconds": wall, "worker_seconds": self.worker_seconds - worker_before,
                    })
                self.dispatcher_seconds += time.perf_counter() - dispatch_started

        def evaluate_single(self, graph, uid_of_individual):
            self.current_id = self.ids[uid_of_individual]
            return super().evaluate_single(graph, uid_of_individual)

        def metric(self, _graph):
            if self.interruption:
                return None
            record = self.outcomes[self.current_id]
            worker_started = time.perf_counter()
            try:
                outcome = evaluator.evaluate(self.current_id, record["graph"])
                if branching:
                    reply_id = outcome.get("id")
                    if type(reply_id) is not int or reply_id != self.current_id:
                        if type(reply_id) is int:
                            self.unknown_result_ids.append(reply_id)
                        raise ValueError(f"Unexpected result ID {reply_id} for {self.current_id}")
                    if ("fitness" in outcome) == ("error" in outcome):
                        raise ValueError("Evaluator must return exactly one outcome")
                    if "fitness" in outcome:
                        fitness = outcome["fitness"]
                        if type(fitness) not in (int, float) or not -1.0 <= fitness <= 0.0:
                            outcome.pop("fitness")
                            outcome["error"] = {"stage": "score", "message": "Invalid validation fitness"}
            except (Exception, KeyboardInterrupt) as exc:
                self.interruption = error_message(exc)
                return None
            finally:
                self.worker_seconds += time.perf_counter() - worker_started
            record.update(outcome)
            return outcome.get("fitness")

    def catalogue_mutation(graph, **_):
        neighbors = catalogue["neighbors"][canonical_id(graph_record(graph))]
        family = choice([family for family in EDIT_FAMILIES if neighbors[family]])
        destination = opt_graph(catalogue["graphs"][choice(neighbors[family])])
        destination.benchmark_edit = family
        return destination

    if branching:
        starting_graphs = [catalogue["graphs"][graph_id] for graph_id in catalogue["starters"]]
        if catalogue_sha256 is None:
            catalogue_sha256 = hashlib.sha256((compact_json(catalogue) + "\n").encode()).hexdigest()
    else:
        starting_graphs = initial_graphs()
    graphs = [opt_graph(record) for record in starting_graphs]
    params = GPAlgorithmParameters(
        pop_size=len(graphs), max_pop_size=len(graphs),
        mutation_types=(catalogue_mutation if branching else MutationTypesEnum.single_change,), mutation_prob=1.0,
        crossover_types=(CrossoverTypesEnum.none,), crossover_prob=0.0,
        elitism_type=ElitismTypesEnum.none, variable_mutation_num=False,
        structural_diversity_frequency_check=-1,
        selection_types=(SelectionTypesEnum.tournament,),
        genetic_scheme_type=GeneticSchemeTypesEnum.generational,
    )
    params.seed = seed
    requirements = GraphRequirements(
        num_of_generations=max_steps, n_jobs=1, parallelization_mode="sequential",
        timeout=None, early_stopping_iterations=max_steps + 1,
        show_progress=False, keep_history=True, history_dir=None,
    )
    if branching:
        requirements.start_depth = requirements.max_depth = 5
        requirements.max_arity = 2
    generation_params = GraphGenerationParams(
        node_factory=GroupedNodeFactory(name for group in OPERATION_GROUPS for name in group),
    )
    verify = generation_params.verifier

    def record_rejection(graph):
        if verify(graph):
            return True
        rejected.append({"graph": graph_record(graph), "generation": evolution_steps,
                         "reason": "GOLEM DAG verifier rejected the graph"})
        return False

    generation_params.verifier = record_rejection
    dispatcher = BudgetedDispatcher(generation_params.adapter)
    objective = Objective({"validation_weighted_f1": dispatcher.metric})
    optimizer = CountedOptimizer(objective, graphs, requirements, generation_params, params)
    dispatcher._cleanup = optimizer.eval_dispatcher._cleanup
    optimizer.eval_dispatcher = dispatcher
    optimizer.stop_optimization.add_condition(
        lambda: len(dispatcher.ids) >= max_attempts, "Evaluation budget reached")
    optimizer.stop_optimization.add_condition(
        lambda: evolution_steps >= max_steps, "Evolution step limit reached")
    optimizer.stop_optimization.add_condition(
        lambda: not optimizer.population or dispatcher.interruption, "No scored parents or dispatcher interrupted")

    optimize_started = time.perf_counter()
    interruption = None
    try:
        optimizer.optimise(objective)
    except (Exception, KeyboardInterrupt) as exc:
        interruption = error_message(exc)
    search_finished = time.perf_counter()
    interruption = dispatcher.interruption or interruption
    records = dispatcher.outcomes
    scored = [row for row in records if "fitness" in row]
    if interruption:
        stop = "evaluator_interrupted" if dispatcher.interruption else "optimizer_error"
    elif len(records) == max_attempts:
        stop = "evaluation_limit"
    elif not scored:
        stop = "no_scored_parents"
    elif evolution_steps == max_steps and (not branching or stop_detail is None):
        stop = "generation_limit"
    else:
        stop = "optimizer_stopped"

    winner = None
    winner_selected_unix_ns = None
    refit = None
    fit = sum(row.get("fit_seconds", 0.0) for row in records)
    score = sum(row.get("score_seconds", 0.0) for row in records)
    timings = {
        "startup_seconds": started - loading, "search_seconds": search_finished - started,
        "fit_seconds": fit, "score_seconds": score,
        "evaluation_other_seconds": max(0.0, dispatcher.worker_seconds - fit - score),
        "exchange_seconds": 0.0, "unclassified_exchange_seconds": 0.0,
        "evolution_seconds": max(0.0, search_finished - optimize_started - dispatcher.dispatcher_seconds),
        "dispatcher_other_seconds": max(0.0, dispatcher.dispatcher_seconds - dispatcher.worker_seconds),
        "search_other_seconds": optimize_started - started,
        "final_refit_seconds": None, "final_score_seconds": None, "final_wall_seconds": None,
    }
    if scored and not interruption and (not branching or stop in ("evaluation_limit", "generation_limit")):
        best = min(scored, key=lambda row: (row["fitness"], row["id"]))
        winner = {key: best[key] for key in ("id", "graph", "fitness")}
        winner_selected_unix_ns = time.time_ns()
        if branching:
            winner["graph_id"] = best["graph_id"]
    if winner is not None and not branching:
        refit_started = time.perf_counter()
        try:
            refit = evaluator.evaluate(winner["id"], winner["graph"], refit=True)
        except Exception as exc:
            refit = {"id": winner["id"], "error": {"stage": "refit", "message": error_message(exc)}}
        timings.update(final_wall_seconds=time.perf_counter() - refit_started,
                       final_refit_seconds=refit.get("fit_seconds"),
                       final_score_seconds=refit.get("score_seconds"))
        refit["graph"] = winner["graph"]

    curve = []
    best_f1 = None
    for row in records:
        if "fitness" in row:
            f1 = -row["fitness"]
            best_f1 = f1 if best_f1 is None else max(best_f1, f1)
        curve.append({"attempt": row["id"] + 1, "best_validation_f1": best_f1,
                      "elapsed_search_seconds": row["elapsed_search_seconds"]})
    project = Path(__file__).resolve().parents[2]
    policy = {
        "policy": "native GOLEM tournament selection, single operation replacement, generational inheritance, "
                  "no crossover or elitism, deduplication by individual UID, sequential cleanup and GC",
    }
    if branching:
        policy = {
            "catalogue_sha256": catalogue_sha256,
            "starting_graphs": starting_graphs,
            "policy": "native GOLEM tournament selection (passes through when all parents are requested), "
                      "uniform available family and destination, fixed mutation probability 1, "
                      "generational replacement, no crossover or elitism, deduplication by individual UID, "
                      "sequential cleanup and GC",
            "reproduction": "native GOLEM proportional controller retries toward 90% valid offspring, "
                            "with a population limit of six",
        }
    counts = {"attempted": len(records), "failed": len(records) - len(scored),
              "successful": len(scored), "reused": dispatcher.reused}
    if folds:
        slots = [slot for row in records for slot in row["folds"]]
        counts.update(charged_slots=len(slots),
                      root_fit_invocations=sum(slot["root_fit_invoked"] is True for slot in slots),
                      unknown_root_fits=sum(slot["root_fit_invoked"] is None for slot in slots))
    if evaluator.manifest.get("policy_sha256"):
        from cv_data import GOLEM_POLICY

        policy["search_policy"] = GOLEM_POLICY
    return {
        "implementation": "golem", "search_started_unix_ns": search_started_unix_ns,
        "winner_selected_unix_ns": winner_selected_unix_ns,
        "manifest": {
            **evaluator.manifest, "build_profile": "python", "search_seed": seed,
            "irongolem_revision": git(project, "rev-parse", "HEAD"),
            "irongolem_dirty": bool(git(project, "status", "--porcelain")),
            "max_attempts": max_attempts, "max_steps": max_steps,
            **policy,
        },
        "counts": counts,
        "evolution_steps": evolution_steps, "stop_reason": stop, "interruption": interruption,
        "stop_detail": stop_detail, "evaluations": records, "winner": winner, "refit": refit,
        "generations": [[dispatcher.ids[ind.uid] for ind in generation]
                        for generation in optimizer.history.generations if generation.label != "final_choices"],
        "rejected_graphs": rejected, "unknown_result_ids": dispatcher.unknown_result_ids,
        "batches": dispatcher.batches, "curve": curve, "timings": timings,
        "timing_notes": "Batch round trips measure in-process dispatcher wall time. Dispatcher overhead includes "
                        "native graph cleanup and garbage collection, outside shared FEDOT evaluation time.",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fedot-root", type=Path, required=True)
    parser.add_argument("--golem-root", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--split-manifest", type=Path)
    parser.add_argument("--branching-catalogue", type=Path)
    parser.add_argument("--cv-folds", type=Path)
    args = parser.parse_args()
    if args.branching_catalogue and not args.split_manifest:
        parser.error("--branching-catalogue requires --split-manifest")
    if args.cv_folds and (not args.branching_catalogue or not 1 <= args.seed <= 10):
        parser.error("--cv-folds requires the branching catalogue and seed 1 through 10")
    with tempfile.TemporaryDirectory(prefix="fedot-golem-pilot-") as directory:
        started = time.perf_counter()
        try:
            catalogue = None
            catalogue_sha256 = None
            if args.branching_catalogue:
                catalogue_bytes = args.branching_catalogue.read_bytes()
                catalogue_sha256 = hashlib.sha256(catalogue_bytes).hexdigest()
                if args.cv_folds:
                    from cv_data import CATALOGUE_SHA256

                    if catalogue_sha256 != CATALOGUE_SHA256:
                        raise ValueError("CV requires the pinned graph catalogue")
                catalogue = parse_catalogue(catalogue_bytes)
                cv_options = {"cv_path": args.cv_folds} if args.cv_folds else {}
                evaluator = Evaluator(args.fedot_root, args.golem_root, Path(directory),
                                      args.split_manifest, branching=True, **cv_options)
            else:
                evaluator = Evaluator(args.fedot_root, args.golem_root, Path(directory), args.split_manifest)
        except Exception as exc:
            report = {
                "implementation": "golem", "stop_reason": "evaluator_startup_failed",
                "interruption": error_message(exc), "evolution_steps": 0, "evaluations": [],
                "counts": dict.fromkeys(("attempted", "successful", "failed", "reused"), 0),
                "winner": None, "refit": None,
            }
            if args.branching_catalogue:
                report["manifest"] = {
                    "search_seed": args.seed, "catalogue_sha256": catalogue_sha256,
                    "max_attempts": BRANCHING_MAX_ATTEMPTS, "max_steps": BRANCHING_MAX_STEPS,
                }
            if args.cv_folds:
                from cv_data import CV_PROFILE, FIT_BUDGET, GOLEM_POLICY
                from frozen_data import FrozenSplit, digest

                report["counts"].update(charged_slots=0, root_fit_invocations=0, unknown_root_fits=0)
                try:
                    split = FrozenSplit(args.split_manifest).manifest
                except (OSError, ValueError, KeyError):
                    pass
                else:
                    report["manifest"].update(profile=CV_PROFILE, fit_budget=FIT_BUDGET,
                                              dataset_id=split["dataset_id"], folds_sha256=digest(args.cv_folds),
                                              frozen_split_sha256=split["frozen_split_sha256"])
                    if "policy_sha256" in split:
                        report["manifest"].update(policy_sha256=split["policy_sha256"], search_policy=GOLEM_POLICY)
        else:
            evaluator_startup = time.perf_counter() - started
            report = run_search(evaluator, args.seed, catalogue=catalogue, catalogue_sha256=catalogue_sha256)
            report["timings"]["startup_seconds"] += evaluator_startup
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    if report["winner"] is None or (report["refit"] is not None and "error" in report["refit"]):
        print(f"FEDOT pilot recorded a failed run in {args.output}", file=sys.stderr)
        return 1
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
