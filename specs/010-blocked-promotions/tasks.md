# Implementation tasks for blocked promotions

[Specification](spec.md) · [Plan](plan.md) · [Source pins](../../benchmarks/010-blocked-promotions/data/sources.json) ·
[Stage contract](contracts/benchmark.md) · [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md)

The orchestrator owns integration and live acceptance. Delegated work
has disjoint file ownership and includes the glossary and exact
acceptance checks. Keep implementation within the benchmark harness.

## Setup

- [x] T001 Verify the input and runtime pins in `benchmarks/010-blocked-promotions/data/sources.json` and `specs/010-blocked-promotions/{plan.md,research.md}` before integration. Recheck both official archive digests, the ordered index and the two leaf and split hashes. Verify the FEDOT and GOLEM revisions, runtime versions and the catalogue fingerprint. Record the baseline in `specs/010-blocked-promotions/progress.md`. Covers FR-001 and FR-003.

## Foundation

- [x] T002 [P] Implement the two parsers and deterministic assignment replay in `benchmarks/fedot_pilot/{blocked_promotions_data.py,test_blocked_promotions_data.py}`. Rebuild both row lineage and predictor/target/group hashes and exact split bytes. Cover bad member bytes, missing columns, linked duplicate groups crossing partitions and lost fold class support. Preserve MovementAAL environment 3 and the 20 UJI publisher test writers. Covers FR-001.
- [x] T003 [P] In `benchmarks/fedot_pilot/{cv_data.py,timed.py,timed.rs,main.rs,worker.py,test_timed.py}`, register `blocked_promotions` with `cv_margin = "0.010"` and the pinned index. Accept only the assigned `shared` Rust 60-second window, dataset, trial, restart and seed. Reject wrong profile, budget, identity and altered margin. Preserve 004–009 behavior. Covers FR-002 and FR-003.
- [x] T004 Integrate staging and parity entry points in `benchmarks/fedot_pilot/{blocked_promotions_data.py,finalist_benchmark.py,cv_benchmark.py,test_blocked_promotions_data.py}`. Use four separate resolved roots. Bind the prepared reserve root and partition fingerprints, expose only development files to the search worker, and produce both live starter receipts through the existing parity path. Reject nested or redirected roots. Depends on T002 and T003. Covers FR-001 and FR-005.

## US1. Substitute one challenger using search CV

**Independent check.** With five saved windows and a full original
shortlist above the boundary, replay both ordered lists. The highest-CV
eligible below-margin vector can come from beyond the top ten. The
starter and two retained challengers keep their order.

- [x] T005 [US1] Add exact-boundary and substitution fixtures in `benchmarks/fedot_pilot/test_finalist_confirmation.py` and implement the shared ranked pool and one-slot rule in `benchmarks/fedot_pilot/finalist_confirmation.py`. Cover equality, the adjacent lower stored value, a highest-ranked replacement outside the top ten, an existing below-margin finalist, no eligible replacement, a short pool, duplicate graph IDs and duplicate vectors, and rank ties. Preserve the 009 diversity choice for the original list. Covers FR-002 and SC-001.
- [x] T006 [US1] Integrate the shared schedule and shortlist replay in `benchmarks/fedot_pilot/{finalist_benchmark.py,finalist_confirmation.py,test_finalist_benchmark.py}`. Prove 100 unique windows with the exact five seeds per trial, ten windows in trial 1, serial clocks, and 20 terminal shortlist outcomes. Bind original and final order, replacement reason, fit identities and five search digests. Reject crossed trial, profile or search evidence and expansion before the two trial 1 audits. Depends on T003, T004 and T005. Covers FR-002, FR-003 and SC-002.

## US2. Compare both rules on shared fits

**Independent check.** Replaying one confirmation fixture gives a
reserve-only winner below the margin and a different CV-gated choice.
A second fixture gives both rules the same winner when the below-margin
finalist loses on reserve. Both rules cite one ledger and consume no
additional fits.

- [x] T007 [US2] In `benchmarks/fedot_pilot/{finalist_benchmark.py,finalist_confirmation.py,test_finalist_benchmark.py,test_finalist_confirmation.py}`, open reserve only after the global shortlist receipt, verified prepared root and matching frozen final shortlist. Charge shortlist construction against the 30 seconds. Verify one evaluator per trial, four or fewer fit attempts, no duplicate admissions, and a terminal zero-fit outcome for an unavailable shortlist or exhausted grant. Extend the cold rehearsal to use both 010 encoded shapes and the 010 shared identity and receipt. Reject a changed sibling receipt before either reserve read. Depends on T006. Covers FR-003, FR-005, SC-002 and SC-003.
- [x] T008 [US2] In `benchmarks/fedot_pilot/{finalist_benchmark.py,finalist_confirmation.py,test_finalist_confirmation.py}`, replay both rules on a single ledger digest. Check a block that returns the starter, a block that promotes another eligible challenger, a below-margin reserve loser, starter and challenger ties, late or failed results, and shared fallback or unavailable decisions. Verify that invalid timing leaves work visible and excludes the scored pair. Depends on T007. Covers FR-004 and SC-001.

## US3. Freeze both choices with sealed holdouts

**Independent check.** Saved ledgers with 20 pairs reproduce all 40
decisions and the reserve comparison. A missing sibling choice stops
comparison. Denied-open fixtures and planted score files demonstrate
that the profile cannot enter the holdout scoring path.

- [x] T009 [US3] Freeze both starters, 40 outcomes, shared confirmation digests and the exact margin in `benchmarks/fedot_pilot/{finalist_benchmark.py,test_finalist_benchmark.py}`. Authenticate the selections before compare. Reject `score` for `blocked_promotions` before resolving any holdout path. Test missing and changed sibling decisions, forged policy and shortlist receipts, planted score evidence, and denied opens for features and labels. Depends on T008. Covers FR-005 and SC-003.
- [x] T010 [P] [US3] Build the reserve-only versus CV-gated report in `benchmarks/fedot_pilot/{finalist_score.py,test_finalist_score.py}` from the saved evidence contract. Report all scheduled trials, the five exposure and block counts, substitutions versus existing finalists, selections, fallbacks and unavailable outcomes. Verify conditional zero-denominator handling, unchanged pairs, valid paired mean and median reserve F1, distinct graphs and vectors, and physical and attributed fit counts. Use a frozen-selection fixture to develop alongside T009. Depends on T008. Covers FR-006 and SC-004.

## Integrated acceptance

- [x] T011 Pass preflight through `benchmarks/fedot_pilot/{test_timed.py,test_finalist_confirmation.py,cv_benchmark.py}`. Stage the byte-verified data. Verify real 60-second cutoff and 30-second blocked cutoff, process-group cleanup and cold four-fit rehearsals for each pinned shape. Verify direct FEDOT parity for both release-pilot fold reports and six starters, with exact row IDs, labels and root feature hashes and pooled F1 within `1e-8`. Record results in `benchmarks/results/fedot-blocked-promotions/checks/`. Depends on T001 through T010. Covers FR-001 and SC-001.
- [x] T012 Run only the two first search trials through `benchmarks/fedot_pilot/finalist_benchmark.py`. Independently verify all ten terminal windows, exact seeds and grants, resource release, and row-aligned pooled CV F1. Save separate search audit evidence under `benchmarks/results/fedot-blocked-promotions/checks/` before any trial 2 window. Depends on T011. Covers FR-003 and SC-002.
- [x] T013 Run the remaining 90 search windows, replay all 100 and freeze all 20 shortlist outcomes through `benchmarks/fedot_pilot/finalist_benchmark.py`. Independently reconstruct the original and final orders, strict 0.010 replacement eligibility, graph and vector identity, and precise charged time. Verify the joint receipt before either reserve bundle is opened. Save evidence under `benchmarks/results/fedot-blocked-promotions/checks/`. Depends on T012. Covers FR-002, FR-003, FR-005 and SC-002.
- [x] T014 Run only the two trial 1 confirmations through `benchmarks/fedot_pilot/finalist_benchmark.py`. Independently verify the two distinct clocks, shared fit ledgers, reserve row alignment and F1, and `shortlist_ns + granted_confirmation_ns == 30_000_000_000` for each launched worker. Reproduce both choices from each ledger and save checks under `benchmarks/results/fedot-blocked-promotions/checks/` before any later confirmation. Depends on T013. Covers FR-003, FR-004 and SC-002.
- [x] T015 Run and replay the remaining 18 confirmations, then freeze all 40 outcomes and both starters through `benchmarks/fedot_pilot/finalist_benchmark.py`. Run development compare only. Independently reproduce block counts, replacements, paired reserve F1 and timing from saved evidence in `benchmarks/results/fedot-blocked-promotions/`. Check that every reserve read followed the joint shortlist receipt and both holdouts stayed sealed from preparation through completion. Depends on T014. Covers FR-005, FR-006, SC-003 and SC-004.
- [x] T016 Run formatting, strict scoped Clippy, targeted Rust and Python tests, and 004–009 entry point regressions. Record live evidence, any failures or unavailable outcomes and the interpretation of zero or sparse blocks in `specs/010-blocked-promotions/progress.md`. Link frozen choices, audits and the development report. Depends on T015. Covers SC-001 through SC-004.

## Dependencies and parallel work

T002 and T003 can run in parallel. T004 integrates their work. US1
produces a replayable shortlist and is the first usable slice. US2
then proves both choices on its shared fits. US3 freezes the complete
suite and reports reserve outcomes. T009 and T010 use the same agreed
record shape with separate file ownership. T011 through T016 run in
order. No live search expands before the independently checked trial 1
search gate, and no reserve confirmation expands before the independent
trial 1 confirmation gate.
