# Implementation tasks for the fixed-time benchmark

[Specification](spec.md) · [Plan](plan.md) · [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md)

The orchestrator owns the launch schedule, both live acceptance gates,
the freeze receipt and the final verification. Each live gate uses
the integrated revision and saves its evidence with the suite.

## Setup and foundations

- [X] T001 [P] Extend `benchmarks/fedot_pilot/{cv_data.py,frozen_data.py,test_cv_data.py}` to load the third allowlisted source manifest, reconstruct exact retained row IDs, and write the timed development and sealed partitions. Regenerate both committed pins and pass finite value, duplicate-label, original ANN boundary, fold disjointness and class checks. Verify both previous CV profiles. FR-001, FR-005.

## US1. Equal launch-to-cutoff time and recoverable evaluations

- [X] T002 [P] Add failing fixtures in `benchmarks/fedot_pilot/test_timed.py` for common clock origin, startup inside the budget, admission strictly before cutoff and accepted completion at cutoff, a late higher score, partial folds, digest or sequence corruption, a torn tail, zero results, duplicate graph IDs and exact fitness ties. Include a virtual-clock run that reaches over 60 evaluations and nine generations. FR-002 to FR-004, SC-001.
- [X] T003 [US1] Implement `benchmarks/fedot_pilot/timed.py` with absolute monotonic deadline, one supervisor per run, separate writer journals and final replay. Send group SIGTERM at cutoff, SIGKILL after 250 ms for survivors, and prove cleanup within 2.000 s. Validate earlier completion preservation and reject invalid evidence through the normal entry point. Depends on T002. FR-002, FR-003, SC-001.
- [X] T004 [P] [US1] Wire timed Rust admission and singleton exchanges through `benchmarks/fedot_pilot/{main.rs,timed.rs,worker.rs,cv.rs}`. Add the existing locked `libc` version to the example's direct dependencies in `benchmarks/Cargo.toml` and `Cargo.lock`. Reuse the loop in `crates/irongolem/src/golem/optimisers/genetic/bounded.rs` for generation and inheritance records. Pass the remaining time to startup and exchange, preserve complete outcomes from a partial generation, and exercise fixed-fit and timed fixtures. Depends on T003. FR-001 to FR-004, SC-001.
- [X] T005 [P] [US1] Publish matching events in the native dispatcher and shared FEDOT evaluator via `benchmarks/fedot_pilot/{baseline.py,worker.py,evaluator.py,dag_evaluator.py,test_cv_evaluator.py}`. Gate admission before each new unit of fit work, publish each complete validated fitness before returning it, and exercise a killed fit whose root status remains unknown. Remove fixed-fit limits from timed GOLEM configuration. Verify fixed-fit regressions. Depends on T003. FR-001 to FR-004, SC-001.

## US2. Independently choose winners and keep test sealed

- [X] T006 [US2] Integrate timed prepare, starter parity evidence, freeze validation and existing scorer gates in `benchmarks/fedot_pilot/{cv_benchmark.py,test_cv_benchmark.py}`. Cover tampering, wrong runtime or policy, incomplete run records and the actual cross-dataset sequence from frozen outcomes to terminal refits, predictions and test labels. Depends on T001, T004 and T005. FR-001, FR-004, FR-005, SC-003.

## US3. Explain throughput and held-out quality

- [X] T007 [US3] Extend `benchmarks/fedot_pilot/{cv_benchmark.py,test_cv_benchmark.py}` to replay 15-, 30-, 45- and 60-second progress, count distinct graph IDs and OOF vectors, and compare both winners and the starter. Reuse shared bootstrap draws and verify six Bonferroni-adjusted two-sided intervals, with fixtures for positive, negative, tied and incomplete comparisons. Report reused fitness and confirmed, failed and unknown fit work. Depends on T006. FR-003, FR-006, SC-004.

## Integrated acceptance

- [X] T008 Exercise both real process entry points via `benchmarks/fedot_pilot/test_timed.py` on the pinned host, including full-duration 60-second fixtures and a stubborn descendant that blocks I/O. Verify cleanup and output recovery, and save records under `benchmarks/results/fedot-fixed-time-benchmark/checks/`. Depends on T004, T005 and T007. FR-002, SC-001.
- [X] T009 Stage both holdouts outside the suite. Run live parity on both development partitions and persist the six starter results and chosen starter per dataset in `benchmarks/results/fedot-fixed-time-benchmark/`. Check model threads, source row alignment, exact matrix digests and pooled F1 within `1e-8`. Depends on T006 and T008. FR-001, FR-004.
- [X] T010 Run one seed 1 pair per dataset from [quickstart.md](quickstart.md#run-seed-1-first-then-complete-the-schedule). Independently replay all four timed records and validate startup accounting, cutoff, resource release, evaluation and distinct counts and winners. Store the evidence in `benchmarks/results/fedot-fixed-time-benchmark/checks/`. Depends on T009. FR-002 to FR-004, SC-002.
- [X] T011 Run the remaining 36 searches in paired seed order and retain all 40 terminal records in `benchmarks/results/fedot-fixed-time-benchmark/{ann-thyroid,wine-quality-white}/runs/`. Verify no overlap or holdout exposure and replay all timed endpoints. Depends on T010. FR-001 to FR-004, SC-002.
- [X] T012 Freeze both starters and all 40 outcomes, then score and compare with the preserved holdouts. Verify the phase order and selection fingerprints in `benchmarks/results/fedot-fixed-time-benchmark/{selection.json,test-refits.json,test-predictions.json,test-results.json,comparison.md}`. Depends on T011. FR-005, FR-006, SC-003, SC-004.
- [X] T013 Run formatting, strict Clippy and the targeted Rust and Python regressions. Independently verify the raw event ledger, all available held-out F1 and the six paired intervals. Record evidence and any unsupported claim in `specs/006-fixed-time-benchmark/progress.md`. Depends on T012. SC-001 to SC-004.

## Dependency gates

The data loader and cutoff fixtures can start independently. Integrate the
two drivers before testing the full-duration process fixtures. The process
gate precedes both live parity checks. Both seed 1 pairs must pass before the
remaining searches. The suite receipt precedes all holdout access.
