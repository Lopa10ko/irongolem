# Tasks for cross-validation winner selection

Follow the [specification](spec.md), [plan](plan.md),
[interface contract](contracts/cv-benchmark.md) and
[GOLEM glossary](../../docs/GOLEM-GLOSSARY.md). Record the baseline,
owned paths, exact checks and results in [progress.md](progress.md).
Mark each task complete after checking the integrated revision.

## Setup and foundations

- [x] T001 Verify the FEDOT and GOLEM revisions, Python environment, release Rust driver and branching catalogue in `benchmarks/fedot_pilot/`. **Acceptance** The sources and catalogue match the plan. A legacy single-split run and the catalogue check provide a regression baseline. Record the environment and results in `specs/004-cv-winner-selection/progress.md`. **Coverage** FR-001.
- [x] T002 Implement CV preparation and validation in `benchmarks/fedot_pilot/{cv_data.py,frozen_data.py,test_cv_data.py}` and the preparation entry point in `benchmarks/fedot_pilot/cv_benchmark.py`. **Acceptance** The loaders reproduce both pinned assignment files byte for byte from the verified archives. Exactly five nonempty, ordered validation lists of sorted, unique source row IDs partition development. Each fit and score partition contains every class. A moved row, mismatched digest, duplicate split or split HAR subject is rejected. The development loader works with test files absent and leaves legacy manifests readable. **Coverage** FR-001, FR-002.

## US1 — Select winners with matched fitting budgets

Independent check. Compare the pooled score and row-indexed predictions
from both live drivers with direct pinned FEDOT calls for fixed DAGs.
Exercise a fold failure and account for all five charged slots.

- [x] T003 [US1] Add the shared fold evaluator and independent oracle in `benchmarks/fedot_pilot/{evaluator.py,dag_evaluator.py,test_cv_evaluator.py}`. **Acceptance** Check exact row-aligned labels, root feature matrices, one shared-node fit per fold and pooled weighted F1 within `1e-8`. Restore the pinned fitting seed per fold. Shuffled parent rows preserve outcomes. A missing row, duplicate row, non-finite score or failed fold removes fitness. A valid zero remains scored. **Coverage** FR-002, FR-003, FR-005, SC-001.
- [x] T004 [P] [US1] Add CV to `benchmarks/fedot_pilot/{main.rs,worker.py}` and the Rust binary's tests. **Acceptance** Reserve five slots per submitted individual before dispatch. A full controlled run consumes 300 slots and confirms 300 actual root invocations within nine steps. Fewer than five remaining slots rejects a submission. A new individual with a repeated graph receives fresh fits. Lost replies preserve charged work and use null for unknown root invocations. The largest pinned six-individual response fits the 1 MiB limit and malformed fold results fail before entering selection. **Coverage** FR-003, FR-004, FR-005, SC-001, SC-002.
- [x] T005 [P] [US1] Add the same fold evaluator and work ledger to the native GOLEM path in `benchmarks/fedot_pilot/{baseline.py,test_baseline.py}`. **Acceptance** Native selection and inheritance stay intact. The same starter order, cap and failure accounting apply. A known-invalid graph rejected before submission costs zero slots. An existing unchanged individual's score is reused without a new fit. Exercise the full cap, a refused partial dispatch, and a duplicate or failed individual ID. **Coverage** FR-001, FR-004, FR-005, SC-002.
- [x] T006 [US1] Integrate the live parity checks in `benchmarks/fedot_pilot/{main.rs,cv_benchmark.py,test_cv_evaluator.py}`. **Acceptance** With both test partitions unavailable, verify the official folds for a starter, deep chain, independent branches and a shared ancestor on each dataset. Both drivers return the same starter values within `1e-8` and agree on the best starter. Confirm the full work ledger with controlled outcomes before launching measured search. **Coverage** FR-001–FR-005, SC-001, SC-002.

## US2 — Freeze choices and seal test access

Independent check. Freeze terminal fixtures with both holdouts unavailable.
Replace or remove one input and verify rejection before reading a test file.

- [x] T007 [US2] Implement the suite freeze and mutation tests in `benchmarks/fedot_pilot/{cv_benchmark.py,test_cv_benchmark.py}`. **Acceptance** Validate exactly 40 scheduled terminal records, each dataset's shared starter, each earliest best individual, five outcomes per submitted ID and all run and input digests. Record starter disagreement or failure as unavailable. Reject missing runs, altered folds, irreconcilable ledgers, differing catalogue fingerprints and changed winners. Retain shorter runs and pairs with unequal actual work as terminal evidence. Write one suite receipt before the scorer receives either holdout. **Coverage** FR-001, FR-002, FR-004–FR-006, SC-002, SC-003.
- [x] T008 [US2] Implement the sealed scorer and phase-order fixtures in `benchmarks/fedot_pilot/{cv_benchmark.py,test_cv_benchmark.py}`. **Acceptance** Verify the receipt and all bound inputs before the first holdout read. Refit each distinct chosen graph once per dataset on all development rows. Finish refit attempts on both datasets before opening either test feature file. Save both sets of predictions and errors before opening either label file. Predict without labels, preserve source row IDs and agree with independent weighted F1 within `1e-8`. Retain failed refits or predictions against the original selection. **Coverage** FR-003, FR-006, SC-003.

## US3 — Decide whether evolution reliably improves on the starter

Independent check. Feed saved outcomes with positive bounds on both
datasets, positive on one only, a zero bound, regressions and missing
pairs into the report.

- [x] T009 [US3] Implement fit-matched checkpoints, the paired bootstrap and the report in `benchmarks/fedot_pilot/{cv_benchmark.py,test_cv_benchmark.py}`. **Acceptance** Report per-seed F1 deltas and work through checkpoints 30, 60, 120, 180, 240 and 300. Only compare timing at an equal count of confirmed root fits. Require 300 charged slots and 300 actual root invocations on both sides, a shared starter score and both winner scores for primary eligibility. Reuse paired seed and test-unit samples across both drivers, using whole HAR subjects and class-stratified student rows. Verify 10,000 replicates, seed 104729 and the 1.25th percentile on deterministic fixtures. Claim reliable improvement only with ten eligible pairs and a strictly positive adjusted lower bound on each dataset. **Coverage** FR-004, FR-007, SC-002, SC-004.

## Integrate and record the measured benchmark

- [x] T010 Execute `specs/004-cv-winner-selection/quickstart.md` and preserve evidence in `benchmarks/results/fedot-cv-benchmark/`. **Acceptance** Save the live parity checks, 40 terminal records, suite selection receipt, both saved prediction sets and the comparison. Verify the live fit ledger for every pair. If failures prevent a complete cohort, keep the full records and report which pairs qualify and why the reliability result remains unestablished. **Coverage** FR-001–FR-007, SC-001–SC-004.
- [x] T011 Run formatting, Rust workspace tests, strict Clippy for the implementation crates, and both CV and legacy Python regression checks. Update `specs/004-cv-winner-selection/progress.md`. **Acceptance** Audit all seven requirements and four success criteria against the finished work. Record exact checks, any existing failures or skipped tests, the verified dataset and selection hashes, and the measured result against the starter. **Coverage** SC-001–SC-004.

## Dependencies and ownership

T001 → T002 → T003 → T004/T005 → T006 → T007 → T008 → T009 → T010 → T011.
T004 and T005 can run in parallel after the shared evaluator is fixed
because the Rust subprocess and native GOLEM dispatcher have separate
owners. The orchestrator owns the joint live parity gate, suite freeze
and measured execution. The measured runs stay serial on the same host.

The first useful increment is US1, a development-only CV search with
verified fit accounting. US2 adds the receipt and sealed scorer. US3
adds the reliability decision before either real test partition opens.
