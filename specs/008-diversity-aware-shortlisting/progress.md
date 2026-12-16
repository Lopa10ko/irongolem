# Diversity-aware shortlisting benchmark progress

The 008 profile uses the [pinned source assignments](../../benchmarks/008-diversity-aware-shortlisting/data/sources.json),
one shared Rust search block per trial and separate confirmation processes
for each rule. The [plan](plan.md) and [tasks](tasks.md) define the phase
gates. Measured evidence belongs in
the suite directory (`benchmarks/results/fedot-diversity-shortlisting/`).

## Implementation checks

- Both original sources reproduced the exact declared row and fold
  assignments. Data fixtures passed on both live sources and on the 007
  source regressions. Reserve and holdout files are staged separately from
  the suite.
- Seventeen timing tests, eleven Rust pilot tests, six schedule and
  receipt tests, and the scoped finalist and CV regressions passed.
  The native GOLEM fixtures passed against the pinned checkout. These
  checks cover the budget identities, shared source digests, shortlist
  choices, separate confirmation evidence and the two-dataset score gates.
- The release pilot uses the pinned FEDOT and GOLEM revisions, Python
  environment and catalogue. Runtime and data digests are recorded in the
  suite policy at preparation.

## Live cutoff and parity

- Both drivers passed the real 60- and 90-second cutoff checks. Their
  longest cleanup was 9.462 ms. The resistant descendant was released in
  258.385 ms. The blocked 30-second confirmation preserved its recorded
  fallback and released resources in 8.250 ms.
- Both cold confirmation rehearsals fit and scored four synthetic
  finalists inside the allowance. The elapsed time including shortlist
  preparation was 14.777 s for the EMG shape and 13.892 s for the mice
  shape.
- Live FEDOT parity passed for EMG and mice before the first timed
  search. Both receipts verified all six starters, score row IDs,
  labels, root feature-matrix digests and pooled weighted F1.
  Cutoff and parity logs (`benchmarks/results/fedot-diversity-shortlisting/checks/`)

## Trial 1 search gate

All 30 search windows completed and passed the independent replay. The
five-window shared block completed 1,663 EMG and 2,014 mice evaluations.
Across both controls and the shared blocks there were 11,009 completed
evaluations. Both seed schedules and 300-second control checkpoints
matched their journals. The largest cleanup took 25.247 ms. The largest
independent F1 difference was `1.67e-16`. The remaining 270 searches
started after both audits passed. Reserve and holdout files stay behind
their phase receipts.
Trial 1 independent audit (`benchmarks/results/fedot-diversity-shortlisting/checks/search-independent-through-1.json`)

## Full search and trial 1 confirmation gates

Independent replay verified all 300 physical windows and 101,531
on-time completed evaluations. Search cleanup took at most 31.530 ms.
The largest independent CV F1 discrepancy was `1.67e-16`.
The global shortlist receipt covered 40 shortlists from 20 shared blocks.
Each shortlist completed construction within 0.666 s. The receipt
SHA-256 is `998f9d1552617ada85b86316425b671f1bdee62e4622e3d40496bbec790161e6`.

The first two confirmation pairs each completed four successful fits per
arm. Their independent audit verified the order, paired shared search
digests, distinct process clocks and the charged 30-second allowance.
The remaining confirmations started after those checks.
Search audit (`benchmarks/results/fedot-diversity-shortlisting/checks/search-independent-through-10.json`) ·
Shortlist audit (`benchmarks/results/fedot-diversity-shortlisting/checks/shortlists-independent.json`) ·
Trial 1 confirmation audit (`benchmarks/results/fedot-diversity-shortlisting/checks/confirmation-independent-through-1.json`)

The host entered low-power sleep at 06:04:59 MSK and woke at 13:18:06
MSK. The pause fell after the trial 1 confirmation audit was persisted
and before the first trial 2 confirmation inputs were written. Both time
budgets and all timed windows use the monotonic launch clock. The pause
belongs to the untimed time between stages.
Power transition log (`benchmarks/results/fedot-diversity-shortlisting/checks/host-sleep-gap.log`)

## Confirmation and holdout scoring

All 40 confirmation windows passed independent replay and each scored
four finalists. The 160 evaluations included no fallbacks or failed or
late outcomes. The largest elapsed confirmation charge, including its
shortlist, was 26.697 s. The 300 physical search windows completed
101,531 evaluations. Totals attributed to each policy count the shared
search twice and sum to 136,159 search evaluations.

The selection receipt froze all 80 policy-trial outcomes, 20 provisional
CV winners and both best starters at 13:27:46.122 MSK. Its SHA-256 is
`446c7a7355c23a805e4f79baa71f21464694462a1780c84cb3a3afae5150531a`.
Both datasets' terminal refits preceded either holdout feature read.
Both sets of holdout predictions were saved before either label read.
Confirmation audit (`benchmarks/results/fedot-diversity-shortlisting/checks/confirmation-independent-through-10.json`) ·
Selection receipt (`benchmarks/results/fedot-diversity-shortlisting/selection.json`)

## Results and verification

- On EMG both shortlist rules chose the starter in all ten trials and
  achieved weighted holdout F1 0.733645. Diversity-aware shortlisting
  raised mean distinct reserve vectors from 3.0 to 3.3, with a median of
  3 for both rules. Median pairwise reserve disagreement rose from
  6.42% to 13.37% when summarized by median across trials.
- On Mice Protein Expression, both rules scored four distinct reserve
  prediction vectors per trial. The median of per-trial median reserve
  disagreement rose from 2.67% to 41.11%. Mean and median holdout F1 fell
  from 0.312892 to 0.268554 and 0.268957, respectively. The diversity arm
  scored lower than each of its four comparators in every trial.
- All eight adjusted intervals included zero. Every trial within a
  dataset shares its holdout, with uncertainty resampled over eight EMG
  participants or 15 mice. The paired comparisons leave the direction
  unestablished under the predeclared rule.
- The independent final audit recomputed the reported statistics using
  saved evidence and verified the access barriers. The maximum absolute
  holdout weighted F1 difference was `1.11e-16`.
- Formatting, strict scoped Clippy and the scoped Python regressions
  passed. The first serial Rust workspace run hit the pre-existing
  `test_minimal_valid_evals` flake documented in benchmark 006. The test
  passed in isolation and the full retry passed 187 tests with 17
  pre-existing ignored tests.

Full comparison (`benchmarks/results/fedot-diversity-shortlisting/comparison.md`) ·
Independent final audit (`benchmarks/results/fedot-diversity-shortlisting/checks/independent-final-audit.json`) ·
Workspace retry (`benchmarks/results/fedot-diversity-shortlisting/checks/rust-workspace-retry.log`)
