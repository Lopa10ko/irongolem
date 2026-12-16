# Implementation Plan: Core graph search

**Branch** `feat/port-golem-optimiser`  
**Date** 2026-12-07  
**Specification** [Core graph search](spec.md)

## Summary

Implement a public, bounded, single-objective search in the existing Rust
library. Import the starting graphs into private search state. Use tournament
selection and single-node mutation from the existing operators. Expose a
batch evaluation callback over owned graph data, then record fitness,
lineage and stopping conditions. Compare the result with pinned Python GOLEM
using fixed candidate traces and repeated live runs.

The next milestone tries one real FEDOT pipeline at a pinned snapshot of
the 1.0.0 refactor. The evaluator boundary gives that trial a place to use
Python fitting and scoring and gives later GPU work a place to accept
batches. [Program scope](../../docs/IRONGOLEM-SCOPE.md)

## Technical Context

| Area | Decision |
| --- | --- |
| Languages and versions | Use the checked-in Rust 1.85.0 toolchain. Run the pinned GOLEM 0.5.0 source with Python 3.10 in an isolated environment. Record the exact interpreter and resolved packages with the run. |
| Dependencies | Reuse the workspace's `rand`, `serde` and `serde_json` dependencies. The first path is synchronous. |
| Platform | CPU reference path on the current macOS host and the Linux Cargo check workflow. GPU execution is covered by a later specification. |
| Storage | Search state and history are held in memory. Examples emit JSON with input configuration and raw outcomes. |
| Tests | Add focused checks to the existing unit target and run them through the public entry point. Keep the comparison harness under `benchmarks/`. |
| Performance | Establish a baseline with equivalent work and report solution quality with runtime. Measure graph conversion and search overhead so their costs can guide the next design change. |

## Constitution Check

| Principle | Evidence in the design |
| --- | --- |
| I. Behavior has a source | [Research](research.md) identifies source symbols, public callers and the differences the new path implements. The fixed trace rechecks the 0.4.2 fixture against GOLEM 0.5.0. |
| II. The Rust core owns graph search | Graph and search changes stay in the library. Rules and the evaluator receive graph data through the public contract. The test target supplies an independent domain type and objective. |
| III. Verify behavior through the normal entry point | Add failing tests for the agreed graph, fitness and budget rules before the corresponding implementation. [Quickstart](quickstart.md) defines acceptance commands. |
| IV. Measure speed at the same work and quality | Compare the fixed trace at equivalent work. For live runs, report the matched controls and distinguish changes to search policy from runtime effects. |
| V. Keep decisions and work in the repository | The plan identifies which code to reuse, the task list maps requirements to ownership and checks, and the progress record carries the last verified state. |
| VI. Use the GOLEM glossary | [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md) is an input to every task. Its definitions govern graph orientation, fitness, population and evaluation. |

## Project Structure

```text
crates/irongolem/src/golem/dag/convert.rs              # inspect and import graph data
crates/irongolem/src/golem/dag/linked_graph.rs         # build a private graph without recursion
crates/irongolem/src/golem/optimisers/genetic/
  bounded.rs                                         # bounded search, evaluation and history
  mod.rs                                             # public entry point
  operators/selection.rs                             # stable order in selection, if needed
irongolem-tests/tests/
  unit.rs                                            # wire target
  unit/optimizers/bounded_search.rs                   # public contract and failure fixtures
benchmarks/
  001-core-graph-search/data/core_graph_search.json   # trace and live-search inputs
  bench_custom.py                                    # pinned GOLEM comparison
  bench_custom.rs                                    # release-mode Rust comparison
  bench_core.rs                                      # core search modes and comparison
  README.md                                          # commands and interpretation
```

Keep the bounded search in one module, with a single run loop. Store
evaluated graph data once in the history and retain individual IDs in
each population. Construct a private linked graph for each mutation.
Reuse tournament selection, single-node mutation, and the run's seeded
`GeneticRng`. Use the legacy `Golem::optimise`
and `EvoGraphOptimizer::optimise` callers as regression checks. Their existing
termination and dispatch policies make them a poor place to insert this
feature's required evaluation accounting.

## Implementation sequence

1. Establish a repeatable baseline and characterize the graph and evaluation
   fixtures. Verify the Python comparison can import the pinned source.
2. Make graph conversion validate input safely and preserve shared parents.
   The optimizer can mutate private graphs. The caller and evaluator read
   independent graph data so they cannot mutate nodes in search or history.
3. Implement bounded evolution through the public entry point. Keep fitness
   comparisons exact for finite single scores. Build the first winning graph
   and its history through the acceptance fixture.
4. Reconcile evaluation results by individual ID. Exercise caller rules,
   score reuse, failed results and limits before connecting the benchmark.
5. Run the fixed trace and the repeated live comparison, then check the full
   Rust workspace. Record failures, benchmark limitations and the evidence
   needed for the FEDOT pilot.

## Design and verification artifacts

- [Research and decisions](research.md)
- [Data model](data-model.md)
- [Rust search and evaluation contract](contracts/rust-search.md)
- [Validation and benchmark quickstart](quickstart.md)
- [Implementation tasks](tasks.md)
