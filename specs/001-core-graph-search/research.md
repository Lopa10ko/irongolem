# Research and design decisions

The [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md) defines the terms below.
The source review used Rust commit `83c8ded491d2` and clean Python GOLEM
0.4.2 at `ae07c3046c6d`. An independent read-only review checked the Rust
callers, graph ownership, failure paths and existing examples. The
benchmark pins GOLEM 0.5.0 at
[`2ee6d82b9e48`](https://github.com/aimclub/GOLEM/tree/2ee6d82b9e4846598020e39d5f052bef2669a7e7).
That revision changed initial-population bookkeeping and the timing of
adapter restoration during verification. The graph edit and objective
fixture is checked against the new revision. [Core changes](https://github.com/aimclub/GOLEM/pull/295) ·
[Verifier changes](https://github.com/aimclub/GOLEM/pull/293)

## Graph ownership and validation

**Decision** — reuse `ConvertedGraph` as the owned graph data at the
bounded path's boundary. Validate endpoint indices, connectedness and
acyclicity iteratively before constructing a private `GraphDelegate`.
Build links in two passes from the ordered node table so the import
does not recurse through ancestors. Use the same indexed conversion for
rules, evaluation, and result inspection.

**Evidence** — `LinkedGraph::clone` shares node handles. The recursive clone
only inserts a node into its memo after copying its parents, which makes the
cycle check a prerequisite for using it. `graph_structure_as_digraph`
already converts content and edges to indices, but indexes the map directly
for parent membership. Extend conversion through a checked path and keep
the current graph algorithms for valid search graphs.
[LinkedGraph](../../crates/irongolem/src/golem/dag/linked_graph.rs) ·
[Conversion](../../crates/irongolem/src/golem/dag/convert.rs) ·
[GOLEM graph rules](https://github.com/aimclub/GOLEM/blob/ae07c3046c6d1c320382fb160b1be80429938f39/golem/core/dag/verification_rules.py)

**Alternatives considered** — handing callbacks `&GraphDelegate` would
allow them to obtain writable node handles through `Graph::nodes`. Replacing
linked nodes across the library would also touch crossover, serializers and
other operators. The first run will measure conversion and graph-copy costs
before a broader storage decision.

## Search, fitness and evaluation

**Decision** — add one bounded search entry point. Reuse tested operator
primitives, with a seeded RNG owned by each run. Use stable order before
sampling and an explicit tie rule for equal finite scores. The dispatcher
accounts for attempted evaluations before submitting each batch and
reconciles all results in input order. The run reports invalid inputs,
failed evaluations and early stops even when it finds a best individual.

**Evidence** — selection deduplicates with `HashMap::into_values` before
sampling, so a fixed seed alone cannot make iteration order stable.
`apply_evaluation_results` drops failures and uses a map that can replace
an earlier result for the same UID. Current fitness validity accepts
`Some(NaN)`. The reproduction controller retries batches to meet a
population target, and the existing population optimizer treats
`final_choices` as a population update. Each differs from the agreed
bounded contract. The legacy callers are `Golem::optimise`, the custom
example and tests for evolution, initial populations and history.
[Selection](../../crates/irongolem/src/golem/optimisers/genetic/operators/selection.rs) ·
[Evaluation](../../crates/irongolem/src/golem/optimisers/evaluation.rs) ·
[Fitness](../../crates/irongolem/src/golem/optimisers/fitness.rs) ·
[Evolutionary optimizer](../../crates/irongolem/src/golem/optimisers/genetic/gp_optimizer.rs) ·
[Public API](../../crates/irongolem/src/golem/api/mod.rs)

**Alternatives considered** — a wrapper over `ReproductionController::reproduce`
would have to infer failures and suppress its retry policy. Replacing the
legacy objective and evaluation interfaces throughout the project would
change callers with contracts beyond this feature. Use one bounded run loop
and reuse existing graph edits and operator code where applicable.

The intermittent `test_minimal_valid_evals` result is a baseline finding.
Its mock selects a fixed fraction and uses sampling. Reproduce the observed
failure before assigning a cause or changing that test. Use scripted success
counts for acceptance of exact bounds.
[Reproduction test](../../irongolem-tests/tests/unit/optimizers/gp_operators/reproduction_controller.rs) ·
[Mock evaluator](../../crates/test-support/src/fixtures/optimisers.rs)

## Evaluator boundary for FEDOT and GPU

**Decision** — a batch carries individual IDs and graph data. The first
contract returns either a finite score or failure for each submitted ID.
Verifying an independent test domain type checks that graph conversion and
evaluation need no Python or GPU dependency in the core. The first FEDOT
trial will pin an exact 1.0.0 refactor commit and determine which graph
updates and metadata the Python fitter and scorer need to return.

**Alternatives considered** — one callback per graph would impose a
round trip per individual on a future bridge. A device-specific interface
would select hardware and execution policy before the first workload is
profiled. A synchronous batch contract covers the first two milestones'
current requirements. [Integration scope](../../docs/IRONGOLEM-SCOPE.md#first-downstream-checkpoint)

## Benchmark design

**Decision** — extend the paired examples. Use a shared fixture of ordered
nodes, parent indices, predefined edits and scores, and compare normalized
results through the pinned Python and Rust graph and objective operations.
The live Rust run calls the bounded search entry point. Record intentional
differences for invalid fitness, identical-score ordering and limits.
Compare time for the fixed work separately from the live search.

For live search use the actual Python `EvoGraphOptimizer` with an
instrumented sequential dispatcher and the public Rust bounded search.
Use explicit initial graphs, an integer objective counting operations
different from the target operation, matching available operations and
graph rules, single-node mutation, one worker, fixed population size and
the same evaluation and generation limits. Cap the Python dispatcher
before submission and count objective calls independently. Disable
crossover, regularization, adaptive settings and periodic diversity in
the Python comparison. Record any remaining selection, inheritance or
retry difference. Live comparisons measure the configured searches.
Attribute timing to the language only where the measured work matches.

**Evidence** — existing examples pre-generate populations and measure a
generation budget. They currently record final fitness and an overall
success flag. Python obtains its example score through a NetworkX
conversion. Those defaults can make time ratios misleading. Use Python
3.10 because it is available locally and the pinned setup declares it.
[Python example](../../benchmarks/bench_custom.py) ·
[Rust example](../../benchmarks/bench_custom.rs) ·
[Pinned Python package requirements](https://github.com/aimclub/GOLEM/blob/2ee6d82b9e4846598020e39d5f052bef2669a7e7/requirements.txt)

**Alternatives considered** — matching seeds and generations alone fails
to control work. Replacing the Python search with a hand-written simulation
would measure a different baseline. Retain all runs and report unmatched
workloads or outcomes explicitly.
