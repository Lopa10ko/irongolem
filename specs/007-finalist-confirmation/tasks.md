# Implementation tasks for finalist confirmation

[Specification](spec.md) · [Plan](plan.md) · [Data pins](../../benchmarks/007-finalist-confirmation/data/sources.json) · [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md)

The orchestrator owns the measured schedule, phase gates and final replay.
Subagents can take independent code tasks with the assigned paths.
The [quickstart](quickstart.md) defines the integrated acceptance commands.

## Foundation

- [X] T001 [P] Implement the 007 data loader and partition staging in `benchmarks/fedot_pilot/{finalist_data.py,frozen_data.py,cv_data.py,test_finalist_data.py}`. Write fixtures that reject changed hashes, overlapping rows, split groups, missing classes and unknown partitions before implementing the loader. Replay both real archives against the committed index files. Preserve the publisher's speaker boundary. Write search, reserve and holdout inputs to their designated paths and rerun the existing data tests. Covers FR-001 and FR-004.
- [X] T002 [P] Add cutoff fixtures in `benchmarks/fedot_pilot/test_timed.py`, then expose reusable window supervision and journal replay in `timed.py`. Cover 60 and 90 seconds, the remainder of the 30-second allowance, startup charging, strict admission, inclusive completion, a better late score, a torn tail, a blocked child and a resistant descendant. Verify no overlap and release within 2.000 seconds with escalation after 250 ms. Covers FR-002, FR-003 and SC-001.

## US1. Search under matched wall time

- [X] T003 [P] [US1] Wire 007 window identity, assigned duration and restart seed into Rust through `benchmarks/fedot_pilot/{main.rs,timed.rs,cv.rs,worker.rs}`. Exercise both search durations through the release entry point. Prove the 60-second checkpoint is computed from the fifth control's 90-second run and that a wrong seed, duration or policy fails before evaluation. Retain the fixed-fit and spec 006 tests. Depends on T001 and T002. Covers FR-001, FR-002 and SC-001.
- [X] T004 [P] [US1] Add the matching 007 policy checks to the native GOLEM driver in `benchmarks/fedot_pilot/{baseline.py,worker.py,test_baseline.py}`. Reuse the shared evaluator and preserve native search settings. Exercise both assigned durations, interruption during an evaluation, partial fit accounting, and the original 006 entry point. Depends on T001 and T002. Covers FR-001, FR-002 and SC-001.
- [X] T005 [US1] Add schedule orchestration in `benchmarks/fedot_pilot/{finalist_benchmark.py,test_finalist_benchmark.py}`. The fixture must reproduce all 300 window identities, both trial 1 search gates, 30 first-trial windows, paired seeds 1–50, rotation and restart order, and the 300/330-second search allocations. Reject cross-policy records, changed runtime pins, missing parity, overlapping time and duplicate launches. Cover a zero-result run and a trial with an invalid window. Depends on T003 and T004. Covers FR-001, FR-002 and SC-002.

## US2. Confirm finalists and score frozen choices

- [X] T006 [US2] Implement charged shortlist construction and the global receipt in `benchmarks/fedot_pilot/{finalist_confirmation.py,finalist_benchmark.py,test_finalist_confirmation.py}`. Test graph IDs sharing an exact row-aligned prediction vector, equal F1 across restarts, the starter vector, and fewer than three eligible challengers. Reproduce the provisional CV winner from existing window records when construction times out. Any missing or altered window or shortlist on either dataset must block reserve access. Depends on T005. Covers FR-002, FR-003, FR-004 and SC-002.
- [X] T007 [US2] Add reserved evaluation and replay in `benchmarks/fedot_pilot/{finalist_confirmation.py,dag_evaluator.py,test_finalist_confirmation.py}`. Fit each graph once from scratch on all search rows and score the reserved rows in order. Log the elapsed shortlist time and exact remaining launch window. Cover zero allowance, startup exhaustion, a missing starter score, a partial challenger, a valid result exactly at cutoff, ties and a better late score. A cold rehearsal completes a starter and three challengers for each shape inside 30 seconds using separate data. A real blocked confirmation process reaches cutoff and verifies cleanup and CV fallback. Depends on T002 and T006. Covers FR-002, FR-003 and SC-001.
- [X] T008 [US2] Extend `benchmarks/fedot_pilot/{cv_benchmark.py,test_cv_benchmark.py,finalist_benchmark.py}` with the 007 parity, selection and scoring paths. Verify both starter receipts. Bind all windows, shortlists, confirmations and effective choices before final refits on search plus reserve. Exercise corruption and attempts to read the other dataset early. Require both datasets' terminal refits before any holdout features and both saved prediction sets before any labels. Keep a failed refit or score against the original graph. Rerun the 004–006 scoring fixtures. Depends on T001 and T007. Covers FR-001, FR-003, FR-004 and SC-003.

## US3. Report quality and work completed

- [X] T009 [US3] Add trial comparison in `benchmarks/fedot_pilot/{finalist_benchmark.py,cv_benchmark.py,test_finalist_benchmark.py}`. A fixture with duplicate graphs and predictions across restarts must distinguish summed completions from distinct unions. Verify confirmation counts and fits separately, paired mean and median weighted F1 and differences, ties, missing scores, the provisional CV comparator and six adjusted intervals with shared group draws. Recompute earliest winners and 300-second control checkpoints on the fixture. Depends on T005 and T008. Covers FR-003, FR-005, SC-002 and SC-004.

## Integrated acceptance

- [X] T010 Prove all three cutoff windows with the real process fixtures and recheck the 30-second cold rehearsals. Stage reserve and holdout roots outside the suite. Pass direct FEDOT search-fold parity on both datasets and persist both six-starter receipts. Check row IDs, labels, exact root matrix digests and pooled weighted F1 within `1e-8`. Save logs under `benchmarks/results/fedot-finalist-confirmation/checks/`. Depends on T001 through T009. Covers FR-001, FR-002 and SC-001.
- [X] T011 Execute and independently audit trial 1 search windows on both datasets. Require all 30 terminal search records, matching seed and time assignments, resource release, and exact checkpoint counts and provisional winners. Both reserved data sets and holdouts stay sealed. Keep these runs as part of the measured suite. Depends on T010. Covers FR-002, SC-001 and SC-002.
- [X] T012 Run and replay the remaining 270 search windows. Freeze all 20 shortlist outcomes and independently verify their elapsed construction and retained selections. Launch only trial 1 confirmations on both datasets and replay their measured fitting, row alignment, remaining allowance, cleanup and winner rules before expanding confirmation. Depends on T011. Covers FR-002, FR-003, SC-001 and SC-002.
- [X] T013 Run the remaining confirmations, audit all 20 terminals and freeze both starters and all 60 policy-trial outcomes. Verify the 330-second allocations and actual elapsed work, run both refit and prediction barriers, then score and independently recompute held-out weighted F1 to `1e-8`. Store receipt, fit, prediction and score records in `benchmarks/results/fedot-finalist-confirmation/`. Depends on T012. Covers FR-002, FR-003, FR-004, SC-002 and SC-003.
- [X] T014 Independently reproduce all count summaries, paired means and medians, intervals and reliability decisions in the comparison under `benchmarks/results/fedot-finalist-confirmation/`. Run formatting, strict Clippy, targeted Rust and Python tests, and prior fixed-fit and 60-second entry point regressions. Record evidence, pre-existing test failures and any benchmark limitation in `specs/007-finalist-confirmation/progress.md`. Depends on T013. Covers FR-005 and SC-004.

## Dependency gates

T001 and T002 can run in parallel. Once both are ready, the Rust and
GOLEM driver tasks can run in parallel. Integrate the schedule and
selection before measured work. Expand search after both trial 1
search audits. Expand confirmation after the global shortlist receipt
and both trial 1 confirmation audits. Holdout reads follow the final
suite receipt and the refit and prediction barriers.
