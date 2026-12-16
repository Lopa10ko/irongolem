# Tasks for the branching FEDOT benchmark

Follow the [specification](spec.md), the [implementation plan](plan.md), and
the project [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md). Record the baseline,
owned paths, exact checks and results in [progress.md](progress.md).
Mark a task complete after checking the integrated revision.

## Setup and foundations — DAG fitting and row alignment first

- [x] T001 Turn the direct-operation oracle and the synthetic planning fixture into regression checks in `benchmarks/fedot_pilot/test_dag_evaluator.py`. **Acceptance** The oracle fits a five-node chain, a polynomial starter, independent branches and a shared-ancestor DAG with the pinned operations. A deliberately reversed parent shows that the unaligned native merge produces the wrong feature blocks. Add checks for missing rows, duplicate rows, conflicting fit labels and scoring inputs with targets. **Coverage** FR-002, FR-003, SC-001.
- [x] T002 Implement the shared DAG evaluation path in `benchmarks/fedot_pilot/{dag_evaluator.py,evaluator.py}`. **Acceptance** Match the oracle's root feature arrays, row-indexed labels and F1 within `1e-8`. Reordering parent rows gives the same result after alignment. Every shared node fits once per fit, malformed parent data fails explicitly, and fit seed 42 reproduces polynomial column selection without changing the caller's RNG state. **Coverage** FR-002, FR-003, SC-001.
- [x] T003 Add the frozen Steel Plates preparation in `benchmarks/fedot_pilot/{frozen_data.py,branching_benchmark.py,test_frozen_data.py}`. **Acceptance** Verify the pinned archive and canonical split fingerprint from the spec. The development package has 1,164 train and 388 validation IDs, and the sealed feature and label files have the same 389 test IDs. All partitions are disjoint, all seven classes occur in each partition, and the development loader works in the absence of both test files. **Coverage** FR-001, FR-005, SC-003.
- [x] T004 Run the fixed DAG parity check through the real request boundary using `benchmarks/fedot_pilot/{main.rs,worker.py,test_dag_evaluator.py,branching_benchmark.py}`. **Acceptance** On synthetic rows and the frozen Steel Plates development rows, compare the direct FEDOT calls with the worker-backed evaluator for the deep chain, polynomial starter, independent branches and shared ancestor. Match root matrices, labels and weighted F1 within `1e-8`. Include reversed parent rows, missing or duplicate rows, shared-node fit counts and a worker invocation without the sealed partition. Complete this check before either measured search. **Coverage** FR-002, FR-003, FR-005, SC-001.

## US1 — Matched search and offspring evidence

The independent story check is a pair of development-only searches from six
starters. Both submit a novel linear offspring and a novel branching offspring
under their shared graph rules and record who produced each one.

- [x] T005 [US1] Generate the shared graph and edit catalogue in `benchmarks/fedot_pilot/{graph_catalogue.py,test_graph_catalogue.py}`. **Acceptance** Regeneration yields the same digest, exactly 1,110 graph IDs and 14,618 directed edits across four edit families, with all graphs reachable from the six ordered starters. Verify preservation of shared nodes, equal IDs under node renumbering, and different IDs for shared versus copied ancestors. Every edit lands on an admitted graph and compares unequal to its parent under pinned GOLEM equality. Both drivers see the same sorted destination choices. **Coverage** FR-001, FR-002, SC-001.
- [x] T006 [P] [US1] Add the Rust mutation hook and lineage to `crates/irongolem/src/golem/optimisers/genetic/{bounded.rs,mod.rs}`, the Rust profile in `benchmarks/fedot_pilot/main.rs`, and targeted checks in `irongolem-tests/tests/unit/optimizers/bounded_search.rs`. **Acceptance** Rust chooses its own parents and catalogue edits, returns exactly the six starters first, preserves parent and edit provenance, and stops at 60 submitted attempts or nine evolution steps. A last short batch consumes only the remaining budget. Interruption and missing or duplicate result IDs preserve accounting and the existing pilot entry points pass. **Coverage** FR-001, FR-002, FR-004, FR-007, SC-001, SC-002.
- [x] T007 [P] [US1] Connect the same catalogue to the pinned GOLEM optimizer and sequential dispatcher in `benchmarks/fedot_pilot/{baseline.py,test_baseline.py}`. **Acceptance** GOLEM owns evolution and uses the same catalogue digest, initial order, mutation policy, caps, CPU settings and fit seed. A failed or duplicate individual ID is never charged twice. Check partial batches, the evaluation and step limits, lineage and reuse. Report actual survivor and reproduction policies. **Coverage** FR-001, FR-002, FR-004, FR-007, SC-001, SC-002.

## US2 — Freeze selection and keep test scoring sealed

The independent story check completes a development search with the test
files absent, then verifies rejection of tampered selections and successful
scoring only through a valid freeze receipt.

- [x] T008 [US2] Implement schedule validation and selection freeze in `benchmarks/fedot_pilot/{branching_benchmark.py,test_branching_benchmark.py,worker.py}`. **Acceptance** Recompute the best starter and earliest submitted tied winner from raw validation records. Freeze all 20 scheduled terminal outcomes, catalogue and split digests, and emit the selection receipt. Missing runs, altered graphs, disagreeing starter scores or changed digests fail before test access. In branching mode the worker accepts development requests and refuses a final refit request. **Coverage** FR-001, FR-004, FR-005, SC-002, SC-003.
- [x] T009 [US2] Implement the separate frozen-graph scorer in `benchmarks/fedot_pilot/{branching_benchmark.py,test_branching_benchmark.py}`. **Acceptance** Validate the receipt and run digests before refit. Refit each distinct selected graph and the best starter from scratch on 1,552 development rows before opening test features. Persist all successful predictions before opening test labels. Each successful result has 389 labels in source-ID order and matches an independent F1 check within `1e-8`. A failed fit or prediction stays attached to the original frozen choice. **Coverage** FR-003, FR-005, FR-006, SC-003.

## US3 — Decide whether evolution beats the best starter

The independent story check uses saved, frozen fixtures for a validation gain
that carries to test, a gain that regresses on test, a tie, and a missing
paired result.

- [x] T010 [US3] Implement the report and its checks in `benchmarks/fedot_pilot/{branching_benchmark.py,test_branching_benchmark.py}`. **Acceptance** Publish validation and test differences to the frozen best starter and preserve wins, ties, losses and unavailable outcomes. Report common attempt checkpoints at 6, 12, 24, 36, 48 and 60, counted node fits and phase timings. Only seed pairs with both 60 attempts and both scores enter the paired endpoint. Test 2,000 shared class-stratified bootstrap replicates with seed 104729 and the same resampled rows for every frozen graph. **Coverage** FR-004, FR-006, FR-007, SC-002, SC-004.
- [x] T011 [US3] Execute the [quickstart](quickstart.md) in `benchmarks/results/fedot-graph-benchmark/` and record evidence in `specs/003-fedot-graph-benchmark/progress.md`. **Acceptance** Save 20 terminal run records and at least one full pair of 60 submissions within nine evolution steps and with both held-out scores. Both drivers show successful deeper linear and branching offspring outside the starting population. Verify the catalogue, starter agreement, selection receipt, fit-before-test order, and all paired gains. **Coverage** FR-001–FR-007, SC-001–SC-004.

## Integration and handoff

- [x] T012 Run repository formatting, workspace tests, strict Clippy and the Wine and Dry Bean pilot regression checks. Record the integrated revision, check results, immutable split and selection digests, report paths and any observed limitations in `specs/003-fedot-graph-benchmark/progress.md`. **Acceptance** Audit all seven requirements and all four success criteria against the integrated run evidence. Retain the Python pins and glossary, and identify any ignored or failed checks. **Coverage** SC-001, SC-002, SC-003, SC-004.

## Dependencies and ownership

| Task | Depends on | Owner or parallel path |
| --- | --- | --- |
| T001 | Approved spec | FEDOT oracle and fixture |
| T002 | T001 | DAG evaluator |
| T003 | T002 | Data preparation and development-only fixture |
| T004 | T002, T003 | Orchestrator verifies the live parity gate |
| T005 | T004 | Shared catalogue and edit proof |
| T006, T007 | T004, T005 | Rust driver and GOLEM reference can proceed in parallel with disjoint paths |
| T008 | T006, T007 | Orchestrator verifies the selection freeze and worker gate |
| T009 | T008 | Sealed scorer |
| T010 | T009 | Comparison and outcome checks |
| T011 | T010 | Orchestrator runs and validates the measured comparison |
| T012 | T011 | Orchestrator audits integration and run evidence |

Authorized assignments include their task and requirement IDs, owned paths,
baseline, source evidence and the project glossary. Integrate and verify the
combined change before closing its tasks.
