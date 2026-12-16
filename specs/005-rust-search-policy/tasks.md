# Implementation tasks for the Rust search policy

[Specification](spec.md) · [Plan](plan.md) · [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md)

The orchestrator owns the dataset pins, integrated verification and freeze
receipt. Preserve the paths and evidence for each gate. Independent tasks
can be assigned separately under the agreed executor policy. All measured
runs wait for the Rust fixtures and both live parity checks.

## Setup and foundations

- [X] T001 Adapt `benchmarks/fedot_pilot/cv_data.py` and `test_cv_data.py` to verify the two allowlisted source manifests, reproduce the new row assignments, and prepare isolated holdouts with `write_sealed_split`. Confirm sorted and exhaustive disjoint partitions, no identical feature vectors, all classes per split and exact digests. Run the new data tests and the prior CV data tests. FR-003 to FR-005.

## US1. Spend the cap on distinct graph evaluations

- [X] T002 [P] [US1] Add focused normal-entry fixtures in `irongolem-tests/tests/unit/optimizers/bounded_search.rs` for repeated canonical destinations, current-batch collisions, a failed dispatch, active parent exhaustion, historical parent fallback, deterministic replay and early termination with a short ledger. Exercise a reachable full-budget graph space with sixty distinct submissions and five fixture fit calls per submission. FR-001, FR-002, SC-001.
- [X] T003 [US1] Implement the indexed distinct policy in `crates/irongolem/src/golem/optimisers/genetic/{bounded.rs,mod.rs}`, then run the bounded search fixtures. Verify original entry points, seeded fitness ordering, inheritance and evaluator interruptions. Depends on T002. FR-001, FR-002.
- [X] T004 [US1] Wire `--search-policy distinct-v1` and catalogue-index conversion in `benchmarks/fedot_pilot/{main.rs,cv.rs}`. Report canonical IDs, parent and mutation, rejected or filtered edit counts and actual work. The Rust CV entry point rejects a missing or inconsistent pin. Run the benchmark binary tests and legacy argument checks. Depends on T001 and T003. FR-001 to FR-003, FR-007.

## US2. Fit matching and a sealed test set

- [X] T005 [US2] Bind the policy pin, binaries, suite inputs and driver policy in `benchmarks/fedot_pilot/{cv_benchmark.py,baseline.py,main.rs}`. Verify in `test_cv_benchmark.py` that mismatched pins, mutated records, wrong policy and invalid lineage are rejected, and valid short or interrupted run records are kept ineligible. Reuse the existing worker protocol and freeze validators. Depends on T004. FR-003 to FR-005.
- [X] T006 [US2] Wire and verify the global fit and score phase barriers in `benchmarks/fedot_pilot/{cv_benchmark.py,test_cv_benchmark.py}`. Use fixtures to verify that tampering blocks test access, both refit records precede either feature read and both predictions precede either label read. Depends on T005. FR-005, SC-003.

## US3. Compare Rust with both references

- [X] T007 [US3] Extend `benchmarks/fedot_pilot/{cv_benchmark.py,test_cv_benchmark.py}` with the two paired contrasts, shared bootstrap samples and measured checkpoints. Validate complete positive, single-contrast, single-dataset, zero-bound, negative and incomplete fixtures. Depends on T006. FR-006, FR-007, SC-004.

## Integrated acceptance

- [X] T008 Run live parity from [quickstart.md](quickstart.md#verify-the-fixtures-then-live-fold-parity) and store both reports under `benchmarks/results/fedot-rust-search-policy/`. Check exact out-of-fold row alignment, root matrix digests, pooled F1 within `1e-8`, failures and six-starter agreement before any scheduled launch. Depends on T007. FR-003, FR-004, SC-002.
- [X] T009 Run and independently audit both seed 1 pairs under `benchmarks/results/fedot-rust-search-policy/{vertebral,waveform}/runs/`. Confirm exactly 300 charged slots and 300 root invocations per driver, six starters and 60 distinct Rust graph IDs. Then run seeds 2–10, preserving all forty terminal outcomes. Depends on T008. FR-003, FR-004, SC-002.
- [X] T010 Run freeze, score and compare from [quickstart.md](quickstart.md#freeze-score-and-report), recording the suite receipt, held-out phase logs, scores and comparison under `benchmarks/results/fedot-rust-search-policy/`. Freeze all scheduled outcomes before scoring either dataset. Depends on T009. FR-005 to FR-007, SC-003, SC-004.
- [X] T011 Review the integrated changes and captured evidence. Run formatting, strict Clippy and the focused Rust and Python regressions. Independently validate the selection, fit accounting, test phase order, F1 and joint claim in `benchmarks/results/fedot-rust-search-policy/comparison.md`. Record results in `specs/005-rust-search-policy/progress.md`. Depends on T010. SC-001 to SC-004.

## Acceptance order

Run T001 and T002 independently. Finish the benchmark fixtures before
live parity. Both parity results gate the two seed 1 pairs, which gate
the remaining 36 searches. The suite receipt gates access to both holdouts.
