# Implementation plan for the FEDOT classification pilot

**Branch** `feat/port-golem-optimiser` · **Date** 2026-12-07 · [Specification](spec.md)

## Summary

Run the Wine search through the irongolem bounded optimizer. Rust selects
parents, mutates and ranks individuals, enforces both limits, and selects the
winner. A persistent local Python process restores and validates each pipeline
with FEDOT, fits its operations, and returns FEDOT's validation fitness. A
pinned GOLEM optimizer runs the same workload through the same Python evaluation
function for the comparison.

The refactor pin's `Pipeline.fit(TensorData)` fails on the required legacy
preprocessors. Use FEDOT's own `PipelineAdapter` and classification verifier,
and its registered operations over `InputData` for the two-node pipeline. This
path ran successfully at the pin. The [research notes](research.md) capture
the failure, the working path and the Rust mutation issue.

## Technical context

| Item | Choice |
| --- | --- |
| Rust | Workspace Rust 2021, Rust 1.85, existing `serde` and `serde_json` dependencies |
| Python | Python 3.10 preflight environment, scikit-learn 1.6.1 and the exact FEDOT and GOLEM source checkouts in the spec |
| Transport | One Python child, line-delimited JSON over pipes, one batch in flight and one sequential CPU evaluation worker |
| Storage | JSON run records and comparison outside the source trees |
| Workload | 106 training, 36 validation and 36 test rows. Two initial graphs, four possible graphs, 12 attempts and 5 evolution steps at most. |
| Verification | Bounded-search regression tests, direct FEDOT parity and protocol tests, then the live run, paired comparison and Rust repeat |
| Performance | Preserve raw timings and actual work per seed. The pilot has no minimum speedup or quality gain threshold. |

## Design

1. **Use the pinned FEDOT operations.** Restore the graph using
   `PipelineAdapter`, verify the classification pipeline, and check the
   pilot's two-node shape. Build fresh training `InputData` with targets and
   scoring `InputData` with features and row IDs. Fit both registered
   operations using `Operation.fit`, and pass the preprocessor output through
   the existing `DataMerger`. Use the same operations' `predict` methods for
   scoring. Align their output to the reference by row ID, then call
   `F1.metric` directly on the tensor target and predictions. Use fit seed 42
   for both search drivers and restore caller RNG state after each fit and score
   so FEDOT's random state stays separate from GOLEM's evolution. Use pinned
   operation defaults for search and `logit(C=0.75)` in one fixed parity case.
2. **Extend the existing bounded search.** Use the existing DAG conversion,
   node factory, tournament, ranking, and attempt accounting. Add a
   caller-configured restriction on operation exchanges within each of two
   allowed groups. Leave the existing factory default intact. Add a shared
   optimizer entry point that takes the configured factory and a fallible
   batch evaluator. Keep `optimise_bounded` as a wrapper. An evaluator
   interruption records failures for the pending IDs and stops. A previously
   scored individual remains in history, and the pilot selects and refits a
   winner only after a normal search stop.
3. **Run one persistent child.** The Rust example launches the pinned Python
   evaluator, validates its ready message and sends batches with run-local
   IDs. The evaluator handles one batch at a time and keeps stdout for replies.
   Use bounded frames, timeouts for startup and each exchange, and child
   cleanup on exit. Rust sends exactly one final refit request after selecting
   a winner. [Evaluation contract](contracts/fedot-evaluation.md)
4. **Compare two search drivers.** Use native GOLEM 0.5.0
   `EvoGraphOptimizer` and its sequential dispatcher, with a pre-dispatch
   attempt cap and a counted evolution step as in `benchmarks/bench_custom.py`.
   Match the two initial graphs, operation exchange groups, search limits, and
   CPU and fitting settings. Run the same Python evaluation in-process for
   GOLEM and through the child for Rust. Keep raw per-seed histories and
   disclose differences in selection, inheritance, duplicate handling, and
   actual work. [Run record and timings](data-model.md)

## Constitution check

| Principle | Design check |
| --- | --- |
| I. Behavior has a source | The spec pins FEDOT and GOLEM. The research notes name the native code paths and the two preflight findings. |
| II. The Rust core owns graph search | Generic search changes stay in `crates/irongolem`. Domain conversion and fitting stay in the example's Python evaluator. |
| III. Verify through the normal entry point | Fixed-graph parity, the real Rust CLI, a repeat, and failure injection cover the handoff and the search limits. |
| IV. Measure speed at the same work and quality | Compare on the same host, separate phases, and retain counts and quality by attempt and elapsed time. |
| V. Keep decisions and work in the repository | [Tasks](tasks.md) name dependencies, owned paths and checks. [Progress](progress.md) records evidence and assignments. |
| VI. Use the GOLEM glossary | Terms follow the existing [glossary](../../docs/GOLEM-GLOSSARY.md). |

## Project structure

| Path | Planned work |
| --- | --- |
| `crates/irongolem/src/golem/optimisers/genetic/{bounded.rs,mod.rs,params.rs}` | Fallible batch evaluation, explicit interruption, generic node exchange groups |
| `irongolem-tests/tests/unit/optimizers/bounded_search.rs` | Tests for within-group mutation and stopping on interruption |
| `benchmarks/{Cargo.toml,bench_core.rs}` | Register the pilot binary and handle the new stop reason in the existing benchmark |
| `benchmarks/fedot_pilot/{main.rs,worker.rs}` | Rust CLI, request exchange, search and run record |
| `benchmarks/fedot_pilot/{evaluator.py,worker.py,baseline.py}` | Shared FEDOT evaluation, child entry point, native GOLEM comparison |
| `benchmarks/fedot_pilot/{test_evaluator.py,test_pilot.py}` | Direct FEDOT parity, failure cases and verification of saved runs |

Follow the [quickstart](quickstart.md) for executable checks once the code
lands. The example uses one CPU worker. FEDOT's device selection and parallel
evaluation can be evaluated on their own workloads later.
