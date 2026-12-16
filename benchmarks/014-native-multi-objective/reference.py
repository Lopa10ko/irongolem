"""Replay graph and fitness fixtures with the pinned Python GOLEM checkout."""

import json
import random
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

COMMIT = "2ee6d82b9e4846598020e39d5f052bef2669a7e7"


def replay(root):
    def git(*args):
        return subprocess.check_output(["git", "-C", root, *args], text=True).strip()

    if git("rev-parse", "HEAD") != COMMIT or git("status", "--porcelain"):
        raise SystemExit("Use the clean pinned GOLEM 0.5.0 checkout")
    sys.path.insert(0, str(root))
    import golem
    from golem.version import __version__
    from golem.core.adapter import register_native
    from golem.core.optimisers.archive.generation_keeper import GenerationKeeper
    from golem.core.optimisers.archive.individuals_containers import ParetoFront
    from golem.core.optimisers.fitness.multi_objective_fitness import MultiObjFitness
    from golem.core.optimisers.genetic.gp_optimizer import EvoGraphOptimizer
    from golem.core.optimisers.genetic.gp_params import GPAlgorithmParameters
    from golem.core.optimisers.genetic.operators.crossover import CrossoverTypesEnum
    from golem.core.optimisers.genetic.operators.inheritance import GeneticSchemeTypesEnum, Inheritance
    from golem.core.optimisers.genetic.operators.selection import Selection, spea2_selection
    from golem.core.optimisers.graph import OptGraph, OptNode
    from golem.core.optimisers.objective import Objective, ObjectiveEvaluate
    from golem.core.optimisers.opt_history_objects.individual import Individual
    from golem.core.optimisers.optimization_parameters import GraphRequirements
    from golem.core.optimisers.optimizer import GraphGenerationParams

    if __version__ != "0.5.0" or Path(golem.__file__).resolve().parent != root / "golem":
        raise SystemExit("Loaded the wrong GOLEM package")
    random.seed(42)

    def population(values):
        return [Individual(OptGraph(OptNode(str(i))), uid=str(i), fitness=MultiObjFitness(vector))
                for i, vector in enumerate(values)]

    def ids(survivors):
        return [int(ind.uid) for ind in survivors]

    objective = Objective({"loss": lambda _: 2}, {"complexity": lambda _: 1}, is_multi_objective=True)
    graph = OptGraph(OptNode("same"))
    assert objective.metric_names == ["loss", "complexity"]
    assert objective(graph).values == (2, 1)
    keeper = GenerationKeeper(objective, keep_n_best=2)
    keeper.append([Individual(graph, native_generation=g, fitness=objective(graph), uid=str(i))
                   for i, g in enumerate([0, 0, 1])])
    assert keeper.archive.maxsize == 10 and ids(keeper.best_individuals) == [2, 0]

    def archive(name, values, capacity, batches):
        front = ParetoFront(maxsize=capacity)
        candidates = population(values)
        expected = []
        for batch in batches:
            front.update([candidates[i] for i in batch])
            expected.append(ids(front))
        return dict(name=name, values=values, capacity=capacity, batches=batches, expected=expected)

    def select(name, values, indices, target):
        candidates = population(values)
        chosen = spea2_selection([candidates[i] for i in indices], target)
        return dict(name=name, values=values, input=indices, target=target, expected=ids(chosen))

    def steady_state(name, values, parents, offspring, target):
        params = GPAlgorithmParameters(pop_size=target, multi_objective=True,
                                       genetic_scheme_type=GeneticSchemeTypesEnum.steady_state)
        candidates = population(values)
        survivors = Inheritance(params, Selection(params))(
            [candidates[i] for i in parents], [candidates[i] for i in offspring])
        return dict(name=name, values=values, parents=parents, offspring=offspring,
                    target=target, expected=ids(survivors))

    def evolution():
        values = [[0, 6], [4, 4], [6, 0], [6, 6], [7, 7], [8, 8],
                  [1, 5], [2, 2], [5, 1], [3, 4], [4, 3], [1.5, 4]]
        size = len(values) // 2
        scored = []

        def index(graph):
            return int(graph.nodes[0].name)

        @register_native
        def advance(graph, **_):
            return OptGraph(OptNode(str(index(graph) + size)))

        def loss(graph):
            i = index(graph)
            scored.append(i)
            return values[i][0]

        metrics = Objective({"loss": loss},
                            {"complexity": lambda g: values[index(g)][1]}, is_multi_objective=True)
        params = GPAlgorithmParameters(
            pop_size=size, max_pop_size=size, multi_objective=True,
            genetic_scheme_type=GeneticSchemeTypesEnum.steady_state,
            mutation_types=(advance,), mutation_prob=1.0, variable_mutation_num=False,
            crossover_types=(CrossoverTypesEnum.none,), crossover_prob=0.0,
            structural_diversity_frequency_check=-1,
        )
        params.seed = 42
        limits = GraphRequirements(num_of_generations=1, keep_n_best=2, n_jobs=1,
                                   parallelization_mode="sequential", keep_history=True,
                                   history_dir=None, show_progress=False)
        graphs = [OptGraph(OptNode(str(i))) for i in range(size)]
        optimizer = EvoGraphOptimizer(metrics, graphs, limits, GraphGenerationParams(), params)
        front = [index(g) for g in optimizer.optimise(ObjectiveEvaluate(metrics))]
        initial, survivors, final = optimizer.history.generations
        assert scored == list(range(len(values)))
        assert [index(i.graph) for i in final] == front
        return dict(values=values, initial=[index(i.graph) for i in initial],
                    survivors=[index(i.graph) for i in survivors], front=front)

    crowd = [[1, 10], [2, 9], [3, 8], [8, 3], [10, 1]]
    density = [[1, 1], [2, 4], [10, 2], [3, 5]]
    return {
        "commit": COMMIT,
        "version": __version__,
        "dominance": [
            dict(left=a, right=b, expected=MultiObjFitness(a).dominates(MultiObjFitness(b)))
            for a, b in [([1, 2], [1, 3]), ([1, 3], [1, 2]), ([2, 3], [2, 3]),
                         ([1, 4], [2, 3]), ([2, 1, 2], [3, 1, 4])]
        ],
        "archives": [
            archive("successive_updates", [[2, 6], [3, 4], [1, 9], [5, 6], [2, 3], [1, 1]],
                    0, [[0, 1, 2], [3], [4], [], [5]]),
            archive("repeat_uid_and_equal_distinct_graph", [[2, 2], [2, 2], [1, 4]],
                    0, [[0, 0], [1, 2], [0]]),
            archive("better_primary_at_capacity", [[3, 6], [9, 1], [1, 8], [2, 7]],
                    2, [[0, 1], [2], [3]]),
        ],
        "selection": [
            select("truncate_crowded_front", crowd, [0, 1, 2, 3, 4], 3),
            select("fill_by_density", density, [0, 2, 1, 3], 2),
            select("uid_order", crowd, [2, 1, 2, 3], 3),
            select("repeat_singleton", crowd, [1, 1], 3),
            select("equal_vectors", [[2, 2], [2, 2], [3, 3]], [0, 1, 2], 2),
        ],
        "steady_state": [steady_state("overlapping_parent", crowd, [0, 2, 4], [1, 2, 3], 3)],
        "evolution": evolution(),
        "quirks": {
            "capacity": archive("worse_primary_at_capacity", [[1, 8], [3, 4], [10, 1]],
                                2, [[0, 1], [2]]) | {"corrected": [[0, 1], [0, 1]]},
            "density": select("zero_filled_distances", density, [0, 1, 2, 3], 2)
                       | {"corrected": [0, 2]},
        },
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -B reference.py GOLEM_ROOT")
    with redirect_stdout(sys.stderr):
        fixture = replay(Path(sys.argv[1]).resolve())
    print(json.dumps(fixture, indent=2))
