# GOLEM glossary

GOLEM is the Graph Optimiser for Learning and Evolution of Models. It searches over
graphs with a caller-provided objective. In AutoML, a graph can describe a pipeline,
and the objective can fit and score it. These definitions refer to the read-only
`GOLEM/` checkout at [0.4.2, `ae07c3046c6d`][baseline]. Later releases can differ.

## Graphs and their domain

In the pipeline `scale → model → ensemble`, `scale` is a parent of `model`.
`ensemble` is the output and is called a **root** in GOLEM.

| Term | Meaning in GOLEM |
| --- | --- |
| Graph, node, edge | A directed graph joins operation nodes with edges from parent to child. The linked implementation stores incoming parents on each node as `nodes_from`. [Graph][graph] · [LinkedGraph][linked] |
| Primary node, root node | A primary node has no parents. A root node has no children. A graph may have more than one root. [Graph][graph] · [Graph utilities][graph-utils] |
| DAG, graph verifier | A DAG is a directed acyclic graph. The linked representation can hold cycles. Verification applies configured rules to decide whether a graph is admissible. The default DAG rules require a root, connectedness and acyclicity. [LinkedGraph][linked] · [Rules][rules] · [GraphVerifier][verifier] |
| Graph depth, length, arity | Depth counts nodes along a longest path in a DAG. The linked implementation reports zero for an empty graph and minus one for a cyclic graph. Length is the number of nodes. For graph generation, arity constrains the number of parents. [LinkedGraph][linked] · [GraphRequirements][requirements] |
| Subtree | In graph operators, the upstream subgraph reached by following parents of a node. Different subtrees can share an ancestor. [Graph utilities][graph-utils] · [Crossover][crossover] |
| Node content, node UID | Content carries an operation name and can carry parameters. The node UID is an identifier used in graph utilities and serialization. [GraphNode][graph-node] · [LinkedGraphNode][linked-node] |
| Descriptive ID, graph equality | The node description incorporates operation content and sorted parent descriptions. A graph's descriptive ID and its equality comparison use different reductions over root descriptions. Tests for identity, equivalence and deduplication need to state which relation they check. [GraphNode][graph-node] · [LinkedGraph][linked] |
| Domain graph, optimization graph | The domain graph belongs to the caller, such as a FEDOT pipeline. `OptGraph` delegates to a linked graph by default, and `OptNode` is a linked graph node. [Optimization graph][opt-graph] · [Adapter][adapter] |
| Adapter, native function | An adapter converts a domain graph into a search graph and restores it for domain code. It can wrap an objective, rule or operator. A registered native function already accepts the search types and bypasses conversion. [Adapter][adapter] |
| Node factory, advisor, random graph factory | The node factory supplies candidate operations. The advisor guides domain-specific edits. The graph factory grows candidate graphs using a verifier. [GraphGenerationParams][optimizer] · [Random graph factory][factory] |

## Fitness and evaluation

| Term | Meaning in GOLEM |
| --- | --- |
| Objective, metric | The objective evaluates a graph with one or more metrics, with quality metrics listed before complexity metrics. A metric is one score, such as validation loss or graph size. [Objective][objective] |
| Fitness | The comparable result of evaluation. GOLEM's metric comparison prefers lower values, while a greater fitness means a better result. An exception while computing a metric produces invalid fitness. [Fitness][fitness] · [Objective][objective] |
| Single-objective fitness | One primary score with optional tie-breakers. GOLEM compares the scores in metric order. [Fitness][fitness] |
| Multi-objective fitness, Pareto dominance | A candidate dominates another if it is at least as good on every compared objective and better on at least one. GOLEM also has a separate lexicographic comparison for ordering fitness values. [MultiObjFitness][multi] |
| Individual, evaluation result | An individual holds a graph, its UID, fitness, metadata and lineage. An evaluation result carries the individual's UID and fitness, and can supply an updated graph and metadata. [Individual][individual] |
| Dispatcher, delegate evaluator | The dispatcher evaluates a population by applying an objective and matching results to individuals. Python GOLEM includes sequential and multiprocessing dispatchers. A delegate evaluator can prepare graphs before local evaluation, such as by fitting them remotely. [Evaluation][evaluation] |
| Evaluation budget | A limit or comparison unit for objective work. In benchmarks, count attempted, successful, failed and reused evaluations explicitly. Two runs with the same generation count can evaluate different numbers of candidates. [Evaluation][evaluation] · [Reproduction][reproduction] |

## Evolution and run records

| Term | Meaning in GOLEM |
| --- | --- |
| Population, generation | A population is a group of individuals used at a search step. A generation records a population with a number and optional label. [Generation][generation] |
| Initial population | The candidates evaluated at startup. The evolutionary optimizer can extend the provided candidates by mutation before the main loop. [EvoGraphOptimizer][gp] |
| Selection, tournament, SPEA2 | Selection chooses individuals for reproduction or survival. Tournament selection chooses the best in sampled groups. SPEA2 uses dominance and density to select among candidates in multi-objective search. [Selection][selection] |
| Mutation, crossover | Mutation changes a candidate. Crossover builds offspring by exchanging structure between candidates. Both can apply graph constraints. [Mutation][mutation] · [Crossover][crossover] |
| Reproduction, inheritance, elitism | Reproduction selects parents, generates offspring and evaluates them. Inheritance chooses survivors from parents and offspring according to the genetic scheme. Elitism can preserve leading individuals. [Reproduction][reproduction] · [Inheritance][inheritance] · [Elitism][elitism] |
| Archive, Hall of Fame, Pareto front | The archive keeps leading candidates across generations. GOLEM uses a Hall of Fame for single-objective search and maintains nondominated candidates for multi-objective search. [GenerationKeeper][keeper] · [Archives][archives] |
| Stagnation, stopping condition | Stagnation records time or generations without tracked improvement. The optimizer stops according to configured limits such as time, generation count or stagnation. [GenerationKeeper][keeper] · [Population optimizer][pop] |
| Lineage, optimization history | Lineage records parent individuals and the operators used to produce offspring. History can store generations, archives, the initial assumptions and the final choices. [ParentOperator][lineage] · [OptHistory][history] |
| Adaptive search | The optimizer can adjust settings such as population size or graph depth as the run progresses. Mutation agents can also learn which operators to use. [EvoGraphOptimizer][gp] · [Operator agent][adaptive] |
| Surrogate evaluation | A model supplies estimated fitness in place of some objective evaluations. [Surrogate dispatcher][surrogate] |

## Related capabilities

| Term | Meaning in GOLEM |
| --- | --- |
| Hyperparameter tuning | A tuner searches operation parameter values according to a search space and objective. [Tuner interface][tuning] |
| Structural analysis | The framework assesses contributions of graph parts through changes such as node or edge removal and replacement. [Structural analysis][analysis] |
| Serialization and visualization | The serializer encodes and decodes supported graphs and histories. Visualization uses graphs or histories to display structure, fitness, and other run details. [Serializer][serializer] · [History visualization][viz] |

[baseline]: https://github.com/aimclub/GOLEM/tree/ae07c3046c6d1c320382fb160b1be80429938f39
[graph]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/dag/graph.py
[linked]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/dag/linked_graph.py
[graph-utils]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/dag/graph_utils.py
[rules]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/dag/verification_rules.py
[verifier]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/dag/graph_verifier.py
[requirements]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/optimization_parameters.py
[graph-node]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/dag/graph_node.py
[linked-node]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/dag/linked_graph_node.py
[opt-graph]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/graph.py
[adapter]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/adapter/adapter.py
[optimizer]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/optimizer.py
[factory]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/random_graph_factory.py
[objective]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/objective/objective.py
[fitness]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/fitness/fitness.py
[multi]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/fitness/multi_objective_fitness.py
[individual]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/opt_history_objects/individual.py
[evaluation]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/genetic/evaluation.py
[generation]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/opt_history_objects/generation.py
[gp]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/genetic/gp_optimizer.py
[selection]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/genetic/operators/selection.py
[mutation]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/genetic/operators/mutation.py
[crossover]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/genetic/operators/crossover.py
[reproduction]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/genetic/operators/reproduction.py
[inheritance]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/genetic/operators/inheritance.py
[elitism]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/genetic/operators/elitism.py
[keeper]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/archive/generation_keeper.py
[archives]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/archive/individuals_containers.py
[pop]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/populational_optimizer.py
[lineage]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/opt_history_objects/parent_operator.py
[history]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/opt_history_objects/opt_history.py
[adaptive]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/adaptive/operator_agent.py
[surrogate]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/meta/surrogate_evaluator.py
[tuning]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/tuning/tuner_interface.py
[analysis]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/structural_analysis/graph_sa/graph_structural_analysis.py
[serializer]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/serializers/serializer.py
[viz]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/visualisation/opt_history/history_visualization.py
