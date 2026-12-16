# Implementation tasks for the CV quality gate

[Specification](spec.md) · [Plan](plan.md) · [Source pins](../../benchmarks/009-cv-quality-gate/data/sources.json) · [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md)

The orchestrator owns the integrated schedule, phase receipts and final
replay. Use the [acceptance commands](quickstart.md) for the measured run.

## Foundation

- [x] T001 [P] Implement archive parsing and frozen split preparation in `benchmarks/fedot_pilot/{quality_gate_data.py,test_quality_gate_data.py}`. Rebuild exact source row and encoding hashes and both split files from the archives. Exercise invalid member bytes, missing columns, duplicates joining source groups, crossed group boundaries and missing classes. Verify the WISDM omissions and Parkinsons subject sampling, all 1,024 group-allocation candidates and the fixed winning seed. Put search, reserve, and holdout inputs in their designated roots. Covers FR-001 and FR-004.
- [x] T002 [P] Wire the 009 profile and immutable string margin `"0.010"` through `benchmarks/fedot_pilot/{cv_data.py,timed.py,timed.rs,main.rs,worker.py,test_timed.py}`. Accept the `shared` Rust block's exact dataset, seed, trial, restart and 60-second allowance. Reject altered pins, margin, driver and duration before measured evaluation. Pass the original 004–008 runtime fixtures. Covers FR-001, FR-002, FR-003 and SC-001.

## US1. Compare both rules using the same timed work

**Independent check.** A synthetic archived trial has five unique 60s
windows, four evaluation slots in one confirmation ledger, and two
selection outcomes whose evidence hashes match.

- [x] T003 [P] [US1] Implement both selection replays in `benchmarks/fedot_pilot/{finalist_confirmation.py,test_finalist_confirmation.py}` using the 008 reserve winner and fallback. Test CV exactly at the `0.010` deficit, an adjacent lower stored decimal, a reserve tie, two qualifying challengers tied in reserve, and the next eligible challenger after blocking the highest reserve score. Verify that CV eligibility cannot change the finalist list or fit order. Cover a missing starter reserve score, absent provisional winner, partial, late and failed results, and missing CV provenance. Covers FR-003 and SC-002.
- [x] T004 [US1] Extend `benchmarks/fedot_pilot/{finalist_benchmark.py,test_finalist_benchmark.py}` with the fixed paired schedule, the shared search record and `audit-search`. Prove 100 unique physical windows, ten in trial 1, five shared seeds per trial, exact allocation, cutoff and group cleanup. Reject duplicate launches, overlapping windows, relabeled identities and trial expansion before both first audits. Depends on T001 and T002. Covers FR-002, SC-001 and SC-002.
- [x] T005 [US1] Integrate the shared 008 shortlist and confirmation path in `benchmarks/fedot_pilot/{finalist_benchmark.py,finalist_confirmation.py,test_finalist_benchmark.py}`. Verify that both selectors use the same five digests, shortlist order, starter receipt and one confirmation ledger. Test at most one fit attempt per admitted finalist, shared counts, charge subtraction, exhausted allowance and schedule overlap. Reject cross-profile, cross-trial and duplicated confirmation work. Reuse 008 evaluator, ranked shortlist, receipts and cutoff. Depends on T003 and T004. Covers FR-002, FR-003 and SC-002.

## US2. Seal both holdouts until every choice is frozen

**Independent check.** A fixture attempts reserve, feature and label
reads after removing or modifying evidence for the other dataset.
Every premature read is blocked.

- [x] T006 [US2] Extend `benchmarks/fedot_pilot/{finalist_benchmark.py,cv_benchmark.py,test_cv_benchmark.py}` to freeze one global shortlist receipt, then all 40 decisions and both starters. Bind both rules to their common confirmation digest and the fixed margin. Test missing and changed sibling decisions, changed shortlist and policy hashes, and the shared refit union. Require both terminal refits before either feature read and both saved predictions before either label read. Preserve the frozen winner when refit or scoring fails. Depends on T005. Covers FR-004 and SC-003.

## US3. Measure paired holdout F1 and gate decisions

**Independent check.** Saved synthetic evidence with identical, changed
and unavailable choices reproduces the selected graph IDs, pairwise
F1 differences, timing and counts without accessing either holdout root.

- [x] T007 [US3] Extend `benchmarks/fedot_pilot/{finalist_score.py,test_finalist_score.py}` to report mean and median F1, paired effects, distinct graph and prediction counts, gate rejections, alternate winners, starter selections and shared fallbacks. Count work once in physical totals and once per rule in policy attribution. Verify identical and unavailable pairs and two adjusted intervals using shared trial and whole-group draws with `family_size=2`. Depends on T005. Covers FR-005 and SC-003.

## Integrated acceptance

- [x] T008 Pass the real 60s Rust cutoff, blocked 30s confirmation and cold four-fit rehearsal for both pinned shapes in `benchmarks/fedot_pilot/{test_timed.py,test_finalist_confirmation.py}`. Stage both datasets. Run live fold parity and verify both six-starter receipts through the release pilot and direct FEDOT. Check exact row IDs, labels, root feature-matrix digests and pooled weighted F1 within `1e-8`. Store evidence under `benchmarks/results/fedot-cv-quality-gate/checks/`. Depends on T001 through T007. Covers FR-001 and SC-001.
- [x] T009 Run both first search trials and independently verify ten physical search windows under `benchmarks/results/fedot-cv-quality-gate/`. Check seed and budget schedules, digest pins, cutoff and resource release. Both audits must pass before any trial 2 window. Depends on T008. Covers FR-002 and SC-001.
- [x] T010 Run the remaining 90 search windows. Replay all 100 windows and freeze all 20 shortlist outcomes under `benchmarks/results/fedot-cv-quality-gate/`. Independently verify the 008 selection order, distinct CV vectors and original search digests for every shared shortlist. Allow reserve reads only after both datasets' shortlists are frozen. Depends on T009. Covers FR-002, FR-003, FR-004 and SC-002.
- [x] T011 Run only the two first confirmations through `benchmarks/fedot_pilot/finalist_benchmark.py`. Independently audit row-aligned scores, one physical evaluator per trial and `charged_shortlist_ns + granted_confirmation_ns == 30_000_000_000` for each launched process. Replay both rules with the same fit and score ledger. Holdout access stays gated. Expand after both confirmations pass. Depends on T010. Covers FR-002, FR-003 and SC-002.
- [x] T012 Run and replay the remaining 18 confirmations. Verify all 20 terminal outcomes and freeze all 40 rule decisions and both starters under `benchmarks/results/fedot-cv-quality-gate/`. Score both holdouts through the refit and prediction barriers. Independently verify identity, phase order and weighted F1 within `1e-8`. Depends on T011. Covers FR-004 and SC-003.
- [x] T013 Independently reproduce the comparison under `benchmarks/results/fedot-cv-quality-gate/`, including gate decisions, paired values and both adjusted intervals. Run formatting, strict scoped Clippy, targeted Rust and Python tests and 004–008 entry point regressions. Record outcome, limitations, failures and raw evidence links in `specs/009-cv-quality-gate/progress.md`. Depends on T012. Covers FR-005 and SC-003.

## Dependencies and parallel work

T001, T002 and T003 have separate file ownership and can run in parallel.
T004 merges data and runtime support. T005 joins the replay and timing
paths. T006 and T007 can run in parallel with separate files. The first
usable slice ends at T005 with both rules replayable from one shared
archive. Full acceptance adds the seals and report, then runs T008–T013
in order.
