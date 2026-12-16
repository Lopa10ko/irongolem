# Implementation tasks for diversity-aware shortlisting

[Specification](spec.md) · [Plan](plan.md) · [Source pins](../../benchmarks/008-diversity-aware-shortlisting/data/sources.json) · [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md)

The orchestrator owns the integrated schedule, evidence and acceptance
gates. Keep implementation local to `benchmarks/fedot_pilot/`. Use
[the validation commands](quickstart.md) for the measured suite.

## Foundation

- [X] T001 [P] Implement the two parsers and split replay in `benchmarks/fedot_pilot/diversity_data.py` and `benchmarks/fedot_pilot/test_diversity_data.py`. Use the 007 partition helper and write only the allowed data to each root. Reconstruct both split files byte for byte from the pinned sources. Exercise changed archive and member bytes, the single truncated EMG row, exact duplicates joining groups, cross-fold and cross-partition groups, and a missing class. Verify canonical row mapping, fit and validation membership, and both group and class counts. Covers FR-001 and FR-004.
- [X] T002 [P] Wire the 008 runtime profile through `benchmarks/fedot_pilot/{cv_data.py,timed.py,timed.rs,main.rs,worker.py,baseline.py}` and add focused tests in `benchmarks/fedot_pilot/test_timed.py`. Pin source/harness/runtime identities and reject an incorrect dataset, suite profile, seed, driver or duration before fitting. Exercise shared 60-second and control 90-second windows through both real driver paths. Keep 004–007 behavior covered by their regression fixtures. Covers FR-001, FR-002 and SC-001.

## US1. Compare shortlist rules on the same search results

**Independent check.** A synthetic five-restart archive produces both
expected shortlists and one provisional winner. A paired-trial fixture
produces 15 physical windows per dataset and only one shared block.

- [X] T003 [P] Implement exact-vector representation and diversity selection in `benchmarks/fedot_pilot/{finalist_confirmation.py,test_finalist_confirmation.py}`. Reuse 007 ranking, fit, score and fallback logic. Test an early duplicate with equal fitness, a candidate beyond rank ten, a candidate matching the starter vector, a max-min tie, and fewer than three eligible vectors. Verify integer disagreement counts, the greedy choices and CV-rank execution order. Covers FR-003.
- [X] T004 [US1] Extend `benchmarks/fedot_pilot/{finalist_benchmark.py,test_finalist_benchmark.py}` with the two-dataset physical schedule and `audit-search`. Prove 300 unique windows, 30 in trial 1, common seeds, block rotation, no overlap, exactly five 60-second shared windows per trial and the continuous fifth control's 60-second prefix. Reject relaunch of terminal keys and later trials without both trial 1 audits. Depends on T001 and T002. Covers FR-002, SC-001 and SC-002.
- [X] T005 [US1] Integrate the two shortlist arms and confirmation keys in `benchmarks/fedot_pilot/{finalist_benchmark.py,test_finalist_benchmark.py}`. Reconstruct both arms from the same five digests. Audit 40 arm-specific shortlist outcomes from 20 shared blocks, balanced order and one evaluator and clock per arm. Reject a changed shared digest, cross-arm receipt, overlap, launch overrun, borrowed time or reused fit. Test incomplete construction, nonpositive remaining allowance, timely partial scores and recorded CV fallback. Depends on T003 and T004. Covers FR-002, FR-003 and SC-002.

## US2. Seal the holdouts until all choices are frozen

**Independent check.** A fixture attempts to read reserve before the
40-key receipt and tries feature and label reads at each prohibited
phase across the two datasets.

- [X] T006 [US2] Extend the final freeze and score wiring in `benchmarks/fedot_pilot/{finalist_benchmark.py,cv_benchmark.py,test_cv_benchmark.py}`. Bind all 80 timed policy-trial outcomes, both best starters and 20 provisional CV winners. Test missing and changed sibling-dataset and sibling-arm records, altered frozen choices and receipt corruption. Require both terminal refits before either feature read and both saved prediction sets before either label read. Keep failed refits and scores against the original frozen choice. Depends on T005. Covers FR-004 and SC-003.

## US3. Measure diversity and held-out quality

**Independent check.** Saved synthetic evidence with repeated vectors,
incomplete fits and paired F1 differences reproduces report values and
reliability decisions without accessing source or holdout files.

- [X] T007 [US3] Extend `benchmarks/fedot_pilot/{finalist_score.py,test_finalist_score.py}` with four comparators, whole-group bounds and all 008 statistics. Verify physical versus policy search totals, graph and vector unions, separate completion counts, shortlist overlap and disagreement, comparable complete reserve pairs, paired mean and median F1, ties, unavailable scores and eight adjusted intervals. Require shared trial and group draws across contrasts. Depends on T005. Covers FR-005 and SC-003.

## Integrated acceptance

- [X] T008 Pass the 60-, 90- and 30-second cutoff and resource-release fixtures and cold four-fit confirmation rehearsal with synthetic data for both pinned shapes. Stage the search bundles in the suite and the reserve and holdout bundles in separate external roots. Run live fold parity and verify both starter receipts through the release Rust pilot and direct FEDOT. Compare exact row IDs, labels and root matrix digests and pooled weighted F1 within `1e-8`. Store evidence in `benchmarks/results/fedot-diversity-shortlisting/checks/`. Depends on T001 through T007. Covers FR-001 and SC-001.
- [X] T009 Run trial 1 on both datasets and independently audit all 30 physical search windows using the saved journals in `benchmarks/results/fedot-diversity-shortlisting/`. Verify seeds, catalogue and split hashes, the single five-window shared block per dataset, control checkpoints, cutoff and group release. Both audits must pass before any trial 2 window. Depends on T008. Covers FR-002 and SC-001.
- [X] T010 Run the remaining 270 searches. Replay all 300 windows and freeze all 40 shortlists before reserve access. Independently recompute the provenance, candidate ranking and prediction disagreements from the same five shared window digests for each pair. Verify shortlist timing and serial execution in `benchmarks/results/fedot-diversity-shortlisting/`. Depends on T009. Covers FR-002, FR-003 and SC-002.
- [X] T011 Run only the four trial 1 confirmations through `benchmarks/fedot_pilot/finalist_benchmark.py` and audit both pairs. Check separate processes, no fit reuse, row-aligned scores, on-time selection and `charged_shortlist_ns + granted_confirmation_ns == 30_000_000_000` for each launched arm. Check skipped launches against their remaining allowance. Keep holdouts sealed. Both dataset audits pass before the remaining 36 outcomes. Depends on T010. Covers FR-002, FR-003, FR-004 and SC-002.
- [X] T012 Run and replay the remaining confirmations. In `benchmarks/results/fedot-diversity-shortlisting/` verify all 40 terminal outcomes and freeze all 80 policy-trial outcomes and both starters. Score both holdouts through the refit and prediction barriers and independently verify row alignment, phase order and weighted F1 to `1e-8`. Depends on T011. Covers FR-004 and SC-003.
- [X] T013 Independently reproduce the comparison under `benchmarks/results/fedot-diversity-shortlisting/`, including count summaries, reserve diversity, paired differences and eight adjusted intervals. Run formatting, strict scoped Clippy, workspace Rust and scoped Python regressions. Record outcome, limitations, failures and raw evidence links in `specs/008-diversity-aware-shortlisting/progress.md`. Depends on T012. Covers FR-005 and SC-003.

## Dependencies and parallel work

T001, T002 and T003 can run independently. T004 merges data and runtime
support. T005 merges the search schedule and shortlist rule. T006 and
T007 can proceed in parallel with separate file ownership. T008 begins
integrated verification, followed by T009–T013 in order. The first
usable slice ends at T005 with both rules replayable from one search
archive. Full acceptance adds the holdout barriers, scoring and report.
