# Tasks for the FEDOT classification pilot

Use the [specification](spec.md), the [implementation plan](plan.md), and
the project [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md). Record the baseline,
owned paths, exact checks and results in [progress.md](progress.md). Each check
runs on the integrated revision before its task is marked complete.

## Setup

- [x] T001 Verify the pinned sources and create the shared configuration and split manifest in `benchmarks/fedot_pilot/evaluator.py` and `benchmarks/fedot_pilot/test_evaluator.py`. **Acceptance** Reject a wrong or modified checkout and a wrong import path before any fit. Record the dependency and CPU settings, dataset fingerprint, and disjoint, exhaustive, stratified 106/36/36 row IDs shared by both drivers. Use fit seed 42, one CPU evaluation worker and one model thread. **Coverage** FR-001.

## Foundations

- [x] T002 [P] Implement and test direct FEDOT evaluation in `benchmarks/fedot_pilot/evaluator.py` and `benchmarks/fedot_pilot/test_evaluator.py`. Use the verified `PipelineAdapter`, registered operations, `DataMerger` and `F1.metric` path. **Acceptance** Every pipeline starts unfitted. Fit uses training IDs, and prediction receives no scoring targets. A preprocessor root fails FEDOT validation with zero fits. A raised fit error, raised score error and non-finite score fail, while a measured zero succeeds. Restore the calling RNG state. Verify preserved names, explicit parameters and parent-to-child edges. **Coverage** FR-002, FR-003, FR-004.
- [x] T003 [P] Extend the existing Rust bounded search in `crates/irongolem/src/golem/optimisers/genetic/{bounded.rs,mod.rs,params.rs}`, update `benchmarks/bench_core.rs`, and exercise it in `irongolem-tests/tests/unit/optimizers/bounded_search.rs`. **Acceptance** The task's two operation groups yield a valid offspring with lineage using seed 1 and the pinned validation fitnesses from the preflight. Existing callers still use the flat factory and pass their tests. Zero budget sends nothing. A last short batch consumes only the remaining budget. A fatal response during an offspring batch charges the outstanding IDs once, keeps earlier results and prevents any further evolution. With all initial attempts failed, there is no winning graph. **Coverage** FR-002, FR-005, SC-001, SC-003.

## US1 — Rust search and FEDOT evaluation

Independent story check is a seed 1 run from the Rust binary, ending with one
FEDOT refit and held-out score for the graph chosen by Rust.

- [x] T004 [P] [US1] Implement the Python child in `benchmarks/fedot_pilot/worker.py`. **Acceptance** The ready message contains the manifest, only replies use protocol stdout, and each individual gets a result or a staged failure. The child handles one batch at a time. A final refit reconstructs the winner, fits on 142 rows and predicts on 36 test rows. A failed refit or score has a separate outcome, with no change to the validation fitness. **Coverage** FR-001, FR-003, FR-004, FR-006.
- [x] T005 [P] [US1] Implement the Rust CLI and evaluator client in `benchmarks/Cargo.toml` and `benchmarks/fedot_pilot/{main.rs,worker.rs}`. **Acceptance** Use version 1 JSON lines and validate request IDs and kinds, a 1 MiB maximum frame, a 120-second startup deadline, and a 30-second batch/refit deadline. Use a short deadline and a fake child to test a hung or lost evaluator, including one that stops reading. A failed exchange records outstanding outcomes with unknown child work where appropriate, stops search, leaves no live child and sends no refit. A normal stop selects the lowest finite validation fitness, breaking ties by earliest submission, and refits exactly once if a winner exists. **Coverage** FR-001, FR-002, FR-003, FR-005, FR-006.
- [x] T006 [US1] Verify the live seed 1 run and implement `verify-run` in `benchmarks/fedot_pilot/test_pilot.py` using the [quickstart](quickstart.md#run-seed-1-first). **Acceptance** A successful FEDOT fit shares the ID of an offspring Rust generated outside the initial population and links to its parent. The winner is no worse on validation than the best initial individual. Its selected graph is restored for a fresh fit, test access starts after selection, and independently rescoring all 36 row-aligned labels agrees within `1e-8`. Verify submitted outcomes, rejections, reuse and both limits from the report. **Coverage** FR-002, FR-004, FR-005, FR-006, SC-001, SC-002, SC-003.

## US2 — Graph conversion and evaluation outcomes

Independent story check is the Rust fixed-batch run compared with direct
FEDOT calls, followed by mixed and malformed replies.

- [x] T007 [US2] Add `--verify-batch` to `benchmarks/fedot_pilot/main.rs`, fixtures alongside `benchmarks/fedot_pilot/test_evaluator.py`, and `verify-batch` to `benchmarks/fedot_pilot/test_pilot.py`. **Acceptance** Four valid graphs cross the real boundary with matching operation names, supplied parameters including `logit(C=0.75)`, and edges. An independent direct FEDOT call gives identical validation labels by row ID and weighted F1 within `1e-8`. A mixed batch preserves a valid score, a preprocessor-at-root failure before fit and a forced fit error using `logit(C=-1.0)`. Exercise arbitrary result order, missing/duplicate IDs, invalid results, unsolicited IDs and a malformed envelope through the Rust client. Use test-only fixtures and fake children. **Coverage** FR-003, FR-004, FR-005, SC-002, SC-003.

## US3 — Pinned comparison and repeat

Independent story check is three runs per driver and another Rust seed 1
run, with each result kept even when a run fails.

- [x] T008 [P] [US3] Add a reference run in `benchmarks/fedot_pilot/baseline.py` using pinned `EvoGraphOptimizer` and `SequentialDispatcher`. Reuse the shared FEDOT evaluator and the cap applied before dispatch demonstrated in `benchmarks/bench_custom.py`. **Acceptance** Match the preset graphs, operation groups, splits, fitting seeds and CPU limits. Native GOLEM drives evolution. Count each submitted UID once, including failures, and use no fit retries or result cache. Test the final partial batch and prove the hard caps of 12 attempts and 5 evolution steps. Select the comparison winner by best observed validation fitness, with the same tie rule, and report actual policy differences. **Coverage** FR-001, FR-005, FR-006, FR-007, SC-003.
- [x] T009 [US3] Complete `compare` in `benchmarks/fedot_pilot/test_pilot.py` and run the [quickstart comparison](quickstart.md#compare-the-three-seeds-and-repeat-rust-seed-1). **Acceptance** Save the two reports for each seed and the Rust repeat plus the comparison summary. Match the shared manifest fields and record fit counts and policy differences. Publish per-seed validation and test F1, best validation F1 against attempts and elapsed search time, and the non-overlapping search timing breakdown including exchange, fitting and scoring. Report final refit separately. The repeated Rust seed 1 agrees on normalized graph sequence, outcomes, counts and winner with fitness within `1e-8`. **Coverage** FR-007, FR-008, SC-004.

## Integration and handoff

- [x] T010 Run formatting, workspace tests, and strict Clippy from the [quickstart](quickstart.md). Record the integrated revision, evidence locations, and any ignored or failed checks in `specs/002-fedot-classification-pilot/progress.md`. **Acceptance** Verify all four success criteria against the saved runs and the requirement table below. Audit the final diff, existing bounded-search caller, and the unchanged glossary. **Coverage** SC-001, SC-002, SC-003, SC-004.

## Dependencies and ownership

| Task | Depends on | Work an authorized executor can take independently |
| --- | --- | --- |
| T001 | Approved spec | Shared environment verification and fixture |
| T002, T003 | T001 | Python evaluation and Rust bounded search have disjoint paths |
| T004, T005 | T002 and T003 | Python worker and Rust driver implement the same contract in separate paths |
| T006 | T004 and T005 | Orchestrator verifies the first integrated Rust run |
| T007 | T006 | Fixed-batch and fault checks share Rust driver and verification files |
| T008 | T002 | Native GOLEM comparison can proceed while the orchestration and fixed-batch work are underway |
| T009 | T007 and T008 | Orchestrator verifies the paired runs and repeat |
| T010 | T009 | Orchestrator verifies the final diff and acceptance evidence |

Deliver seed 1 first. The orchestrator owns integration and review of
whichever tasks are delegated. Parallel assignments use disjoint paths and
the contract in this feature directory.

## Acceptance traceability

| Spec requirement | Primary checks |
| --- | --- |
| FR-001 | T001 manifest and wrong-source checks, T008 shared inputs, T009 paired manifest check |
| FR-002 | T002 native FEDOT path, T003 mutation, T006 shared Rust offspring and fit ID |
| FR-003 | T007 direct parity and mixed/malformed replies |
| FR-004 | T002 features and targets, T006 split isolation and refit order |
| FR-005 | T003 limits and stop conditions, T005 loss, T007 reply accounting, T008 native cap |
| FR-006 | T004 refit contract, T006 independent held-out score |
| FR-007 | T008 native comparison, T009 timings, work and quality |
| FR-008 | T009 seed 1 repeat |
