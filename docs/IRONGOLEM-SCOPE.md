# irongolem program scope

Status — draft for maintainer discussion.

irongolem will reimplement GOLEM's framework capabilities in Rust, with better
evolutionary search for AutoML pipelines as the long-term goal. The project will
measure how quickly it finds good candidates, how good those candidates are, and
how much of the runtime belongs to graph search, evaluation, and model fitting.
The [glossary](GOLEM-GLOSSARY.md) defines the terms used here.

## Reference and compatibility

- The first behavioral reference is local GOLEM 0.4.2 at
  [`ae07c3046c6d`][golem]. Pin a clean Python revision and dependency set for every
  benchmark and compatibility suite.
- The standalone search benchmark uses GOLEM 0.5.0 source at
  [`2ee6d82b9e48`][golem-benchmark]. Replay the original fixture on that revision
  before comparing live searches.
- FEDOT is undergoing its 1.0.0 refactor on [`refactor/fedot_1.0.0`][fedot-refactor].
  The inspected commit, [`d1875e7a`][fedot-version], requires
  `thegolem>=0.5.0,<0.6.0`. The inspected [Fedot.Industrial revision][industrial-version]
  pins that commit. These observations describe the inspected snapshots. For each
  consumer trial, pin the chosen consumer revision and resolve its GOLEM version anew.
- Preserve useful documented or consumer-observed behavior by default. Write a
  regression fixture and document the expected result when fixing an upstream bug
  or changing a behavior that consumers can observe. The current Rust implementation
  is a prototype. Its graph layout, APIs, and modules may change as the evidence
  warrants.
- Full coverage means users can perform the framework's supported tasks. Decisions
  about Python import compatibility, historical JSON import, and plugin compatibility
  need a named consumer or artifact and a release milestone.

## Capability inventory

This draft proposes the order of evidence. A row is a future feature-spec boundary.

| Area | Scope to specify | Completion evidence |
| --- | --- | --- |
| Core graph search | Graph representation, inspection and edits, validation, adaptation, population evaluation, fitness, single-objective evolution and history | A caller completes a bounded search, receives valid ranked candidates and can inspect the run. [First feature spec](../specs/001-core-graph-search/spec.md) |
| Evolutionary methods | Multi-objective search and archives, graph generation, operator coverage, alternate optimizers, adaptive and surrogate search | Reference cases for selection and failure behavior, paired quality comparisons, and fixed-budget vs. fixed-time search results |
| Parallel and GPU evaluation | CPU parallelism, batch evaluation, remote dispatch where required, GPU-backed evaluators and device scheduling | A real GPU workload produces equivalent evaluation results within a stated tolerance and meets a declared throughput or time-to-quality target. CPU-only runs remain available. |
| AutoML consumers | Pipeline conversion and evaluation, custom rules and operators, stopping, history, diagnostics and error propagation | Execute a representative FEDOT composition task, then verify the relevant Fedot.Industrial extensions on a pinned consumer setup. |
| Remaining framework services | Tuning, graph metrics and structural analysis, serialization and migration, visualization, public API and user-facing utilities | A capability-by-capability inventory with a test or supported migration for each public behavior in the release scope |

The prototype [deferred test list](../irongolem-tests/tests/unit/DEFERRED.md)
describes current coverage. The full rewrite includes a decision for each deferred
capability in a later feature specification.

## Rewrite milestones and remaining work

Use this table to resume development. A passing consumer experiment
establishes behavior for its pinned workload. Each new general-purpose
capability also needs a Rust caller and focused tests.

| Spec | What carries forward |
| --- | --- |
| [001 · Core graph search](../specs/001-core-graph-search/spec.md) | Checked graph conversion, bounded optimization, history, evaluation IDs and failures. |
| [002 · Classification](../specs/002-fedot-classification-pilot/spec.md) | Rust generates graphs. A pinned FEDOT process fits and scores them. |
| [003 · Branching graphs](../specs/003-fedot-graph-benchmark/spec.md) | Shared ancestors, aligned rows and direct DAG fitting parity. |
| [004 · Cross-validation](../specs/004-cv-winner-selection/spec.md) | Fold membership, pooled predictions and physical fit counts. |
| [005 · Search policy](../specs/005-rust-search-policy/spec.md) | Distinct indexed graph search, lineage and finite catalogue exhaustion. |
| [006 · Fixed time](../specs/006-fixed-time-benchmark/spec.md) | Admission, completion, deadlines and partial batch handling. |
| [007 · Confirmation](../specs/007-finalist-confirmation/spec.md) | Five independent restarts, reserve scoring and a joint freeze. |
| [008 · Diversity](../specs/008-diversity-aware-shortlisting/spec.md) | Distinguish graph coverage from prediction coverage on grouped data. |
| [009 · CV gate](../specs/009-cv-quality-gate/spec.md) | Compare selection rules on shared fits using the declared 0.010 margin. |
| [010 · Blocked promotions](../specs/010-blocked-promotions/spec.md) | One-slot substitution and reserve-only reporting under a permanent seal. |
| [011 · Restart reuse](../specs/011-cross-restart-cache/spec.md) | Earlier fresh evaluations, exact fold payloads and physical work accounting. |
| [012 · Library evaluation](../specs/012-core-evaluation-cache/spec.md) | Workload isolation, batch dispatch, reusable CPU workers and a second development split. |
| [013 · Native evolution](../specs/013-native-evolution/spec.md) | Generation accounting, reproducible population ordering, inheritance and elitism. |
| [014 · Multi-objective search](../specs/014-native-multi-objective/spec.md) | Scored Pareto archives, SPEA2 survivor selection and a live GOLEM 0.5.0 reference generation. |
| [015 · Batched multi-objective evaluation](../specs/015-batched-multi-objective/spec.md) | CPU batches, reusable score vectors across restarts, numeric graph buffers and a device callback checked against 014. |
| [016 · Metal evaluation](../specs/016-metal-evaluation/spec.md) | Explicit device selection, capped buffers and measured arithmetic DAG evaluation against two CPU pools. |
| [017 · GPU kernel optimization](../specs/017-metal-kernel-optimization/spec.md) | Vectorized arithmetic evaluation, multiple threadgroups per graph, streamed samples, bounded cache entries and smaller temporary graph buffers. |
| [018 · Asynchronous evaluation](../specs/018-async-evaluation/spec.md) | Two in-flight batches per population, one aggregate Metal memory limit and a matched comparison with synchronous evaluation. |
| [019 · Complete search profiles](../specs/019-search-profile/spec.md) | Complete search timing, memory, cache reuse, paired CPU and Metal controls, and a breakdown of offspring generation. |
| [020 · Native graph equality](../specs/020-graph-equality/spec.md) | Exact structural comparison, live root lookup and separate measurements of the mutation and crossover changes. |
| [021 · Indexed mutation](../specs/021-indexed-mutation/spec.md) | Private indexed topology for a single operation exchange, isolated candidates, custom verifier parity and paired time and memory measurements. |
| [022 · Allocation reuse](../specs/022-allocation-reuse/spec.md) | Allocation lifetimes, reusable mutation buffers, compact reverse edges and paired peak RSS checks for large searches. |
| [023 · Structural variation](../specs/023-structural-variation/spec.md) | Private DAG edits, packed child lookup and subtree exchange with seeded mutation, crossover and mixed search checks. |

The [seven-way comparison](../specs/017-metal-kernel-optimization/progress.md)
preserved CPU search decisions. On the M3 Pro the fastest GPU variant
more than doubled median throughput versus the original Metal kernel.
Eight CPU workers still led when packing, transfers and synchronization
were included for a single batch.

For [eight consecutive batches](../specs/018-async-evaluation/progress.md),
asynchronous Metal at 64 groups achieved 1.58× the synchronous median
and 2.06× the eight-worker CPU median. In the
[complete searches](../specs/019-search-profile/progress.md), neither
Metal path consistently beat both CPU pools.

The [four-build comparison](../specs/020-graph-equality/progress.md)
found a 1.49× median paired speedup over a fresh 019 control with the
same scores and search histories. In the final build, asynchronous Metal
beat both CPU pools consistently in one of 12 settings with uncached
work. CPU remains the default.

[Indexed mutation](../specs/021-indexed-mutation/progress.md) preserved
the 020 trajectories and cut median paired search time by 34.37%. Peak
RSS increased on deeper graphs.

[Buffer reuse and compact child lookup](../specs/022-allocation-reuse/progress.md)
reduced peak RSS by a median 4.16 MiB against 021 for populations of 512
with 16–18 nodes. All 60 paired histories matched. [Spec 023](../specs/023-structural-variation/progress.md)
preserved all structural search traces against 022 and reduced time in
359 of 360 measured pairs. Peak RSS fell in 318 pairs, including all 120
at population 512. The 32-node arithmetic limit leaves the performance
of edits above 64 links open.
The remaining graph operators, tuning and Fedot.Industrial integration
also need their own evidence.

## Performance and search quality

Use the existing [custom-graph example](../benchmarks/README.md) to start the
benchmark discussion. Its toy metric measures search behavior with inexpensive
evaluations. A real AutoML task is also necessary to see how much end-to-end time
changes once model fitting dominates.

| Comparison | Required controls and measurements |
| --- | --- |
| Graph operations | Use fixed inputs and operations. Include shared ancestors and a range of graph sizes. Record runtime and allocations or peak memory. |
| Native evolutionary search | Keep the objective, initial population, constraints, operator policy and successful evaluation budget comparable. Report attempts, failures, reused scores, runtime, evaluations per second and quality across repeated seeds. Use fixed candidate traces for exact matching and seed distributions for live search. |
| FEDOT and Fedot.Industrial | Use the same datasets, splits, metric direction, model backends, hardware and resource budget. Report time to a predeclared quality target, quality after a fixed evaluation budget and after a fixed wall-clock budget, and fitting, conversion and search times. Keep the final test set outside the search. |
| GPU | Record device, precision, seeds, batch and worker limits, memory and transfer costs. Verify execution on the selected device and attribute the result to the measured stage. Compare with a resource-matched reference where available. Report CPU-to-GPU gains separately from language and algorithm changes. |

The optional Metal evaluator requires an explicit device and memory limit.
An unavailable device returns an error. Port another graph or evolution kernel to the GPU when
profiling and an equivalent-work comparison show an advantage for the target
workload.

Measure equivalent Rust and Python search before changing operators or search
policies. Test algorithm improvements against both the pinned Python search and
the Rust parity baseline. The benchmark plan will predeclare a practical quality
tolerance and a speed or time-to-quality threshold before evaluating a proposed
optimization.

## Redesign candidates grounded in source

| Existing behavior | Development implication |
| --- | --- |
| `LinkedGraph.node_children` scans the node list. Root discovery calls it for each node. [LinkedGraph][linked] | Profile traversal and structural verification first. Compare representations with edit, traversal and copy benchmarks. |
| The graph ID concatenates root descriptions, while equality compares a set of those descriptions. Node descriptions sort their parent descriptions. [LinkedGraph][linked] · [GraphNode][graph-node] | Specify node identity, graph equivalence and deduplication separately. Include equal labels, shared ancestors, and changed root or parent order in fixtures. |
| The adapter handles concrete Python types and inspects the first element of sequences. [Adapter][adapter] | Specify what crosses the boundary, with checks for empty input, aliases in a graph, and results associated with the right individual. |
| The Python fitness less-than comparison returns true for an invalid left operand, including two invalid values. [Fitness][fitness] | Preserve the useful rule that failed evaluations cannot win. Spell out ties, invalid results, and non-finite score handling. |
| FEDOT uses direct evaluator and reproducer hooks. Industrial subclasses the evolutionary optimizer and dispatcher. [FEDOT hooks][fedot-hooks] · [Industrial optimizer][industrial-optimizer] · [Industrial dispatcher][industrial-dispatcher] | Verify custom evaluation, graph updates and metadata in a real consumer. A small pipeline round-trip gives earlier evidence than implementing the entire extension surface first. |

## First downstream checkpoint

Agreed on 2026-12-07 — after the first native search slice, run one FEDOT
composition task using Rust search with the Python pipeline fitter and scorer
at a pinned snapshot of the 1.0.0 refactor. Verify graph conversion and evaluator
hooks at that snapshot. Recheck them against the eventual release revision before
claiming compatibility with FEDOT 1.0.0. The long-term choice of keeping Python
consumers or rewriting them remains open. Fedot.Industrial is the next consumer
to validate because it extends the optimizer and dispatcher more deeply.

The [FEDOT classification pilot specification](../specs/002-fedot-classification-pilot/spec.md)
pins the refactor snapshot and defines the workload and acceptance checks.
The [implementation plan](../specs/002-fedot-classification-pilot/plan.md)
and [tasks](../specs/002-fedot-classification-pilot/tasks.md) define how to
run and verify the pilot.

The [deeper and branching FEDOT benchmark specification](../specs/003-fedot-graph-benchmark/spec.md)
defines the next paired comparison and tests gains against the best starting
pipeline on a sealed UCI Steel Plates Faults split.

The [implementation plan](../specs/003-fedot-graph-benchmark/plan.md)
and [tasks](../specs/003-fedot-graph-benchmark/tasks.md) put DAG fitting and
row alignment before the measured searches.

[golem]: https://github.com/aimclub/GOLEM/tree/ae07c3046c6d1c320382fb160b1be80429938f39
[golem-benchmark]: https://github.com/aimclub/GOLEM/tree/2ee6d82b9e4846598020e39d5f052bef2669a7e7
[fedot-refactor]: https://github.com/aimclub/FEDOT/tree/refactor/fedot_1.0.0
[fedot-version]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/pyproject.toml#L23
[industrial-version]: https://github.com/aimclub/Fedot.Industrial/blob/861d70d484e3a0d5c9cd9d5500975e14dcd71553/pyproject.toml#L16
[linked]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/dag/linked_graph.py
[graph-node]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/dag/graph_node.py
[adapter]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/adapter/adapter.py
[fitness]: https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/optimisers/fitness/fitness.py
[fedot-hooks]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/optimisers/evaluation_hooks.py#L92
[industrial-optimizer]: https://github.com/aimclub/Fedot.Industrial/blob/861d70d484e3a0d5c9cd9d5500975e14dcd71553/fedot_ind/core/optimizer/IndustrialEvoOptimizer.py#L63
[industrial-dispatcher]: https://github.com/aimclub/Fedot.Industrial/blob/861d70d484e3a0d5c9cd9d5500975e14dcd71553/fedot_ind/core/repository/IndustrialDispatcher.py#L49
