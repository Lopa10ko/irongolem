# Implementation tasks

[Spec](spec.md) · [Plan](plan.md) · [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md)

## Foundation

- [x] T001 [P] Pin and independently replay two fresh group-aware sources in `benchmarks/011-cross-restart-cache/data/` and `benchmarks/fedot_pilot/cross_restart_data.py`. Check group and linked duplicate isolation and all-class coverage. FR-003.
- [x] T002 [P] [US1] Implement Rust lookup, workload checks and timed hit records in `benchmarks/fedot_pilot/timed.rs`. Add regressions for a valid hit and changed provenance. FR-001, FR-002, SC-001.
- [x] T003 [US1] Authenticate predecessor inputs and verify source identity, exact payload and zero physical fits in `benchmarks/fedot_pilot/timed.py` and `cv_benchmark.py`. Test corrupted and invalid evidence and timing. FR-001, FR-002, SC-001.

## Paired benchmark

- [x] T004 [US2] Integrate the pinned profile, matched schedules, stage receipts and sealed reserve boundary via `cv_data.py`, `quality_gate_data.py`, `finalist_benchmark.py` and `finalist_confirmation.py` under `benchmarks/fedot_pilot/`. Verify both arms' grants and strict phase ordering. FR-003, FR-004, FR-005, SC-002, SC-003.
- [x] T005 [US3] Freeze four decisions and two starters, deny holdout scoring, and report paired reserve and work counts through `benchmarks/fedot_pilot/finalist_score.py`. FR-005, FR-006, SC-003, SC-004.

## Acceptance

- [x] T006 Run cutoff, Rust, Python, workspace regression and live fold parity checks on both datasets. Record baseline and evidence in `progress.md`. SC-001, SC-002.
- [x] T007 Run both sealed paired trials, verify hit parity and work, then freeze all shortlists and run the confirmations. Replay the frozen report and record remaining uncertainty in `progress.md`. SC-001 through SC-004.
