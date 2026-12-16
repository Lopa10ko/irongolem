# Blocked-promotions benchmark implementation and results

- **Stage** S3 implementation, S4 measured acceptance and S5 evidence review complete
- **Scope** Spec 010 and the existing finalist benchmark harness
- **Control** Reserve-only selection on the same fits as the 0.010 CV gate
- **Stop condition** Freeze both starters and all 40 decisions, then replay
  and report using development data. Both holdouts stay sealed.

[Specification](spec.md) · [Plan](plan.md) · [Tasks](tasks.md) · [Source pins](../../benchmarks/010-blocked-promotions/data/sources.json)

## Baseline and input verification

The workspace starts at `48c83b4` with the local 007–009 harness work.
Spec 010 changes the benchmark harness and its checks. The agreed
catalogue, optimizer, split rules, fit budget, comparator and metric
define the implementation scope.

Both archives, source index, leaves, split files and catalogue matched
their SHA-256 pins. Independent parsers reproduced the source encodings,
disjoint groups, class coverage and exact assignments. The runtime
verified Rust 1.85.0, Python 3.10.18, NumPy 1.26.4 and scikit-learn 1.6.1.
The expired temporary evaluator checkouts were recreated from the
exact pinned FEDOT and GOLEM commits in the local repositories.

## Preflight

The exact stored 0.010 boundary passed. The adjacent lower F1 was
eligible to fill one slot. Fixtures covered selection beyond the top
ten, distinct prediction and graph identities, the existing
below-margin case, and the shared fallback and receipt checks.

MovementAAL exposed two legacy binary limits during preflight. FEDOT's
default binary path scores one class and the pilot's manifest check
required three classes. The benchmark now calls FEDOT's weighted
calculation for binary 010 data and the timed pilot accepts two
classes for this profile. The independent scorer verified the
prescribed weighted F1. The failed preflight used synthetic or search
data only and completed before measured work.
Binary rehearsal log (`benchmarks/results/fedot-blocked-promotions/checks/rehearsal-binary-default.log`) ·
Initial manifest rejection (`benchmarks/results/fedot-blocked-promotions/checks/initial-binary-parity-rejected.json`)

Both cold rehearsals fit and scored four synthetic finalists within
the allowance. The charged times were 13.500 s for MovementAAL and
14.738 s for UJI. The blocked 30-second confirmation preserved its
shared fallback and released the process group in 6.965 ms.

Both datasets passed live fold parity and all six starter fits before
measured work. Rust and direct FEDOT agreed on validation row IDs,
labels and root feature-matrix digests. Pooled weighted F1 agreed
within `1e-8`. The two holdouts are outside the measured suite under a
directory with mode 000. Only staging received its path.
Preflight checks (`benchmarks/results/fedot-blocked-promotions/checks/`)

The final release binary passed its live 60-second cutoff and released
the Rust process group in 6.659 ms. The focused Rust pilot suite
passed 13 tests, the timing and finalist batch passed 50, and the
direct CV evaluator batch passed five. Formatting and strict scoped
Clippy passed.
Final binary cutoff (`benchmarks/results/fedot-blocked-promotions/checks/final-binary-cutoff.log`)

## Measured search recovery

The desktop restart interrupted the trial 1 supervisor after six
complete windows. UJI trial 1 restart 2 reached its driver cutoff and
left no supervisor receipt or terminal run. The partial journal is
preserved as an interrupted infrastructure attempt. The same seed
was rerun after the suite lock became available and the journals were
no longer open. The six completed windows were retained. Policy and
physical benchmark totals describe the shared terminal evidence and
exclude this separately disclosed interrupted attempt.
Interrupted journal (`benchmarks/results/fedot-blocked-promotions/checks/interrupted-desktop-restart/uji-shared-01-2/`)

### Trial 1 search audit

All ten 60-second windows passed both replays before trial 2.
MovementAAL completed 2,534 evaluations over 580 distinct graphs and
37 distinct CV prediction vectors. UJI completed 1,677 evaluations
over 586 distinct graphs and 34 distinct vectors. The longest
process-group cleanup was 26.055 ms and the largest independent F1
difference was `3.33e-16`.
Independent trial 1 audit (`benchmarks/results/fedot-blocked-promotions/checks/search-independent-through-1.json`)

### Full search and joint shortlist freeze

Independent replay verified 100 windows, totaling 39,901 admissions
and 39,801 completed evaluations. Each window had one unfinished
evaluation at cutoff. The longest process-group cleanup was
31.902 ms. Weighted CV F1 replay agreed within `3.33e-16`.

All 20 shortlist outcomes matched independent reconstruction from the
original five search digests, the live starter and the exact decimal
margin. MovementAAL retained a below-margin finalist in each original
shortlist. UJI applied one substitution in each of its ten trials.
Maximum shortlist construction took 0.312 s. The joint receipt
SHA-256 is `ac1741eeb84412ce18c5e03eb58c939be490ab1688476d1e5ac11c8bbe1fe9bd`.
Full search audit (`benchmarks/results/fedot-blocked-promotions/checks/search-independent-through-10.json`) ·
Independent shortlist replay (`benchmarks/results/fedot-blocked-promotions/checks/shortlists-independent.json`)

### Trial 1 confirmation audit

Each dataset ran one shared confirmation with four successful fits.
The shortlist charge and the launch allowance summed to exactly
30 seconds in each case. Actual charged times were 16.980 s on
MovementAAL and 15.319 s on UJI. The independent replay verified
row-aligned weighted F1 and both decisions from the same ledger.
The gate kept the reserve-only choice in both first trials.
Independent trial 1 confirmation replay (`benchmarks/results/fedot-blocked-promotions/checks/confirmation-independent-through-1.json`)

## Frozen reserve comparison

All 20 confirmations passed independent replay and scored four
finalists each. No finalists failed, timed out or used the fallback.
The longest charged shortlist and confirmation took 16.980 s.
Combined shortlist and confirmation work used 313.374 s of its
600-second allowance.

The suite froze both starters and all 40 decisions at 21:36:22.890
MSK on December 14, 2026. The selection
SHA-256 is `0bc6c2273818721082cffe77d6eedade0740bb07eecccdb9bc78d9737c33df4f`.
Each pair shares the same shortlist and confirmation digests.
Independent replay matched all decisions, both reserve comparisons
and the 6,600-second physical allowance. Every reserve read followed
the joint shortlist freeze. Both holdouts stayed behind the mode 000
directory. The suite produced its reserve comparison without holdout
refits, predictions or scores.
Full confirmation audit (`benchmarks/results/fedot-blocked-promotions/checks/confirmation-independent-through-10.json`) ·
Frozen choices (`benchmarks/results/fedot-blocked-promotions/selection.json`) ·
Independent final replay (`benchmarks/results/fedot-blocked-promotions/checks/independent-final-audit.json`)

| Dataset | Applied substitutions | Trials with a scored below-margin finalist | Below-margin finalist beat starter on reserve | Blocked promotions | Reserve-only F1 mean / median | CV-gated F1 mean / median |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| MovementAAL | 0 / 10 | 10 / 10 | 0 / 10 | 0 / 10 | 0.830714 / 0.830714 | 0.830714 / 0.830714 |
| UJI Pen Characters v2 | 10 / 10 | 10 / 10 | 0 / 10 | 0 / 10 | 0.949682 / 0.949682 | 0.949682 / 0.949682 |

All 20 paired F1 differences were zero. MovementAAL selected the
starter in every trial. Every UJI winner beat the starter's reserve
F1 of 0.935010 and cleared the CV cutoff. The substituted UJI finalist
trailed the starter on reserve by 0.052348 to 0.082286. Adding the
below-margin finalist ensured exposure to the threshold. In this suite
that finalist never qualified for promotion on reserve.
Development report (`benchmarks/results/fedot-blocked-promotions/comparison.md`)

## Regression and convergence

The Rust workspace passed 189 tests with 17 pre-existing ignored
tests. Formatting and strict scoped Clippy passed. The Python
entry-point regression batch passed 78 tests, the direct FEDOT CV
batch passed five, and the native GOLEM comparison batch passed 13.
All 15 data checks for 008–010 passed with pinned archives. Two 007
data fixtures passed and its optional archive replay skipped because
the original temporary archive was unavailable.
Rust workspace tests (`benchmarks/results/fedot-blocked-promotions/checks/rust-workspace.log`) ·
Python regressions (`benchmarks/results/fedot-blocked-promotions/checks/python-regressions.log`) ·
007 data fixtures (`benchmarks/results/fedot-blocked-promotions/checks/python-007-data-fixtures.log`)

Spec Kit convergence verified FR-001 through FR-006 and SC-001
through SC-004 against the implementation, tests and run receipts.
The current harness, release binary and graph catalogue match the
measured fingerprints. All 16 tasks are complete. Self-review
scored 96/100 after checking the exact margin, stage ordering, fit
accounting and replay. The live suite contains zero blocked
promotions, so the positive block paths are verified by fixtures.
Both holdouts remain sealed and holdout quality is unmeasured.
