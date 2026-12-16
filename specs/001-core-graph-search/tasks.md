# Tasks: Core graph search

Use the [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md), [specification](spec.md),
[plan](plan.md), [Rust contract](contracts/rust-search.md) and
[quickstart](quickstart.md) in every assignment. A task with `[P]` can run
alongside the tasks named in the dependency notes once its prerequisites
are complete. Each assignment must include a base revision, owned paths,
the requirement IDs and the acceptance command.

## Phase 1 — Setup

- [x] T001 Confirm the Rust and clean GOLEM revisions, rerun the Rust baseline with the fallback SDK if necessary, and verify Python 3.10 can import the pinned optimizer from an isolated environment. Record commands, resolved packages and existing failures in `specs/001-core-graph-search/progress.md`. **Acceptance** Record the results of those commands and classify blocked dependencies separately. FR-009, SC-004.

## Phase 2 — Shared fixtures

- [x] T002 Prepare `benchmarks/001-core-graph-search/data/core_graph_search.json` with five ordered starting graphs, a shared parent, an explicit operation catalogue, predeclared graph edits, and exact fitness expectations. Include source pointers and account for changes in parent order when comparing representations. **Acceptance** Both fixture readers can use ordered nodes and parent indices. The known winner, shared-parent case and expected deletion with `single` can be checked by hand. FR-001, FR-002, FR-005, FR-008, FR-009, SC-001.

## Phase 3 — User Story 1, bounded search

Independent check — run `cargo test -p irongolem-tests --test unit bounded_search`
and see the known winner, exact attempt limit and repeatable history.

- [x] T003 [US1] Wire `irongolem-tests/tests/unit.rs` to `irongolem-tests/tests/unit/optimizers/bounded_search.rs`. Add failing graph contract checks for shared parents, multiple roots, unsupported endpoint indices, isolated graphs, cycles and deletion with `single`. **Acceptance** The tests compile as the entry point is introduced and exercise the expected results, including the failing cases on the pre-fix code. FR-001, FR-002, SC-001, SC-003.
- [x] T004 [US1] Add checked graph import and inspection in `crates/irongolem/src/golem/dag/{convert,linked_graph}.rs`. Validate node indices and DAG rules before constructing private linked nodes. Preserve shared parents and operation parameters. **Acceptance** The graph checks from T003 pass, and the existing DAG tests still pass. FR-001, FR-002, FR-008, SC-001, SC-003.
- [x] T005 [US1] Add tests for known improvement after two evolution steps, intact inputs and stable normalized history in `irongolem-tests/tests/unit/optimizers/bounded_search.rs`. Include zero limits and a batch that exceeds the remaining budget. **Acceptance** The public checks expose the missing behavior before the implementation and compare two seeded runs, including their counters. FR-003, FR-005, FR-006, FR-007, SC-001, SC-002.
- [x] T006 [US1] Implement and export the public bounded search in `crates/irongolem/src/golem/optimisers/genetic/{bounded.rs,mod.rs}`, using a run-owned seed, existing tournament and single-node mutation, and stable ranking and history. Change `crates/irongolem/src/golem/optimisers/genetic/operators/selection.rs` only if needed to preserve input order in tournament sampling. **Acceptance** T005 passes through the public entry point and the existing focused selection and custom optimizer tests pass. FR-003, FR-005, FR-006, FR-007, SC-001, SC-002.

## Phase 4 — User Story 2, domain evaluation and failures

Independent check — send graph data through a separate test domain type, return
results in reversed order, and check diagnostic outcomes by individual ID.

- [x] T007 [US2] Add adapter, caller-rule and evaluator contract tests to `irongolem-tests/tests/unit/optimizers/bounded_search.rs`. Exercise mixed outcomes, missing, duplicate and foreign IDs, NaN and infinity, no scored parents, and reuse of a retained individual's score. **Acceptance** The tests distinguish invalid graphs, evaluation failures and score reuse. A finite score arriving after malformed data still belongs to the right individual. FR-002, FR-004, FR-005, FR-006, FR-008, SC-002, SC-003.
- [x] T008 [US2] Complete batch reconciliation, caller verification and score reuse in `crates/irongolem/src/golem/optimisers/genetic/bounded.rs` and connect test-domain conversion through the checked graph functions. **Acceptance** T007 passes and `attempted == successful + failed` holds for all scripted runs. Missing or duplicate outcomes consume one attempt each and cannot rank. FR-002, FR-004, FR-005, FR-006, FR-008, SC-002, SC-003.

## Phase 5 — User Story 3, reproduce the Python comparison

Independent check — run both quickstart modes against the shared fixture and
compare by mode, seed, actual work and fitness.

- [x] T009 [P] [US3] Extend `benchmarks/bench_custom.py` with fixed candidate traces and live GOLEM comparison. Cap work in the sequential dispatcher before submission, count actual objective calls independently, and record effective policy and environment. **Acceptance** Both Python quickstart commands produce raw reports. The cap is never exceeded and unsuccessful runs appear as explicit outcomes. FR-009, SC-001, SC-004.
- [x] T010 [P] [US3] Extend `benchmarks/bench_custom.rs` and `benchmarks/bench_core.rs` with both modes, reporting the same fields as the Python harness. Use the public bounded search and release builds. Compare expected equality on the fixed trace and show work or policy differences for live search. **Acceptance** Both Rust quickstart modes run and comparison refuses a speedup claim for incomparable timing data. FR-009, SC-001, SC-004.
- [x] T011 [US3] Run both comparisons and document exact commands and interpretation in `benchmarks/README.md`. Record artifact locations and any run failures in `specs/001-core-graph-search/progress.md`. **Acceptance** The fixed trace reconciles all expected outputs and the live run reports all ten seeds with work counts, elapsed time and fitness for each implementation. FR-009, SC-001, SC-004.

## Phase 6 — Integrated verification

- [x] T012 Run the quickstart Cargo checks on the combined revision and record output and outstanding issues in `specs/001-core-graph-search/progress.md`. Recheck the existing reproduction test under the same baseline conditions if it fails. **Acceptance** All feature tests pass. Any legacy failure has a baseline comparison and the drift status is explicit. Check the agreed reference differences, task evidence and glossary compliance before closing the feature. FR-001–FR-009, SC-001–SC-004.

## Dependencies and parallel work

| Ready task | Prerequisite |
| --- | --- |
| T001 | Planning artifacts |
| T002 | T001 |
| T003 → T004 → T005 → T006 | T002 |
| T007 → T008 | T006 |
| T009 and T010 | T008 and the same verified T002 fixture. The Python and Rust examples are owned separately. |
| T011 | T009 and T010. The orchestrator owns the joint report and documentation. |
| T012 | T011 |

Integrate graph conversion and the standalone search first, then verify the
batch contract. Complete the reference and live comparisons before starting
the FEDOT pilot. Mark tasks complete after the corresponding check passes
on the integrated revision and update the progress record before handing off.
