# Benchmark specification for a CV quality gate

- **Working branch** `main`
- **Created** 2026-12-10
- **Status** Ready for planning

Test whether requiring CV support for a reserve winner improves
holdout weighted F1 at 330 seconds per trial. In benchmark 008, the
Mice kNN finalists won on reserve and lost on holdout. Both trailed the
starter by more than 0.010 F1 on pooled search CV. The existing
shortlist's logistic winner trailed the starter by 0.002204 on CV and
kept its small reserve gain on holdout. Finalist choices audit (`benchmarks/results/fedot-diversity-shortlisting/finalist-choice-audit.md`) ·
[GOLEM glossary](../../docs/GOLEM-GLOSSARY.md)

## User scenarios and testing

### Compare two winner rules given identical evidence (P1)

1. One trial runs five 60-second Rust searches and has one 30-second
   allowance to build and evaluate the benchmark 008 diversity-aware
   shortlist. Both selection rules use the same search records, ordered
   finalist graphs and completed reserve results, verified by matching
   digests. The same fits count toward both policy allowances and occur
   once in the physical suite.
2. A fixture gives three challengers different CV and reserve scores.
   Replay shows when the gate keeps the reserve-only winner, picks the
   next eligible challenger or returns the starter. Include a candidate
   exactly on the CV boundary, one just below it, and reserve-score ties.

### Freeze both choices before opening either holdout (P1)

1. Reserve access follows the suite-wide shortlist freeze. Holdout access
   follows a separate receipt binding both selection rules' terminal
   outcomes across both datasets. A missing or changed record from either
   dataset blocks the next phase.
2. Both datasets' terminal refits precede either holdout feature read.
   Both prediction sets are saved before either holdout label read.

### Measure holdout quality and the gate's decisions (P1)

1. The report shows the paired holdout F1 change and how often the gate
   kept or blocked the reserve-only winner. It reports whether a block
   led to another challenger or the starter.
2. Independent replay reproduces the choices, fit and evaluation counts,
   mean and median F1, paired differences and group-resampled intervals.

### Edge cases

- With fewer than three distinct challenger vectors available, evaluate the
  shorter shortlist in its frozen order. Only on-time, valid scores can
  select a finalist. A missing or changed CV score or prediction record
  makes its provenance invalid and blocks a valid comparison.
- If shortlist construction or confirmation times out before a valid
  starter reserve score is available, both rules return the same flagged
  provisional CV winner from the on-time search records. An empty search
  with no provisional winner yields a shared unavailable outcome.
- With a valid starter score, a failed, partial or late challenger is
  ineligible under both rules. If no challenger meets the gate, the gated
  rule returns the starter. A failed final refit or score preserves the
  frozen choice and makes its holdout F1 unavailable.
- A timing violation in the shared work makes both outcomes ineligible
  for the paired quality analysis. Keep the terminal records and work
  counts for interrupted, invalid and unavailable trials.

## Requirements

### Functional requirements

| ID | Requirement | Acceptance evidence |
| --- | --- | --- |
| FR-001 | Use two fresh group-aware datasets with five search folds, reserved development rows and a sealed holdout each. | Recompute pinned row assignments and group boundaries. Verify class support and live FEDOT fold parity before timed work. |
| FR-002 | Give both rules the same five 60-second search windows, one 30-second confirmation allowance and exactly the same finalists and fits. | One physical record set per paired trial. Replay shows matching input hashes and counts, valid budgets and cutoff, and at most one fit attempt per admitted finalist. |
| FR-003 | Predeclare the CV margin of 0.010 on the weighted F1 scale and apply it only to final selection. | Verify the immutable margin and replay both choices, including the boundary, tie, fallback and partial-result cases. |
| FR-004 | Freeze both rules' outcomes and the best starter across both datasets before holdout access. | Verify input and output hashes and replay the access sequence through both refit and prediction barriers. |
| FR-005 | Compare the gated rule with reserve-only selection on each holdout and account for changes in promotion. | Independently reproduce paired F1, gate decisions, work counts and group-resampled intervals from saved evidence. |

### Benchmark protocol

#### Fresh splits and fixed workload

Use two tabular multiclass datasets from different domains that irongolem
has not used for tuning or measurement. Pin a defensible observation group
for each dataset. Keep source groups and exact predictor duplicates
together across partitions and validation folds. When a duplicate links
source groups, treat the connected groups as one unit for splitting and
resampling. Use five group-disjoint search folds and more than two
independent groups in each reserved partition and holdout. Require every
class in each partition and validation fold. Preserve a publisher holdout
boundary when it meets those conditions. Freeze source identities, rows,
groups and folds before fitting.

Use the graph catalogue, Rust optimizer settings, six ordered starters,
FEDOT revision and fitting seed from benchmark 008. Keep one CPU evaluator
worker and one model thread on a single pinned host. FEDOT fits and scores
graphs proposed by Rust. [Fixed workload and runtime](../008-diversity-aware-shortlisting/plan.md#technical-context)

#### Shared 330-second allowance

Run ten paired trials per dataset with five preassigned restart seeds
per trial. Each restart starts a fresh optimizer and evaluator with the
original starters. Before measured search, select each dataset's best
starter by pooled search CV weighted F1 from the six live starter results.
Apply the existing starter order for ties. Freeze each trial's shortlist
using benchmark 008's diversity-aware rule. Include that starter and the
top CV challenger, then fill up to two slots from the top ten distinct CV prediction vectors
using maximum minimum prediction disagreement. Keep the existing CV rank
and execution order. [Shortlist rule](../008-diversity-aware-shortlisting/spec.md#shortlist-and-confirmation-rules)

Fit each finalist once on all search rows, starting with the starter.
Score it on the reserved development rows. The 30-second allowance
covers shortlist construction, evaluator startup, fitting, scoring and
result exchange. Deduct construction time from the evaluator's launch
allowance. Admit work strictly before cutoff and accept valid complete
outcomes through cutoff. Record cleanup and scheduling pauses separately.
Both selectors replay the same terminal on-time record. This replay
uses saved scores and consumes no extra model fits or evaluations.
Report one physical 330-second allowance per pair and the full allowance
for each policy. [Cutoff contract](../006-fixed-time-benchmark/contracts/timed-benchmark.md)

#### Winner rules

Use unrounded stored pooled weighted CV F1 and reserve weighted F1 on
the 0–1 scale. Freeze the margin at **0.010 absolute F1** for the whole
suite before collecting fresh benchmark evidence. This margin limits
the allowable CV deficit at promotion and applies to both datasets.

| Rule | Choice with a valid reserve score for the starter |
| --- | --- |
| Reserve-only | Choose the largest valid on-time reserve F1. Break exact ties in favor of the starter, then by the original challenger CV order. |
| CV-gated | A challenger qualifies when `challenger_cv >= starter_cv - 0.010` and `challenger_reserve > starter_reserve`. Choose the largest reserve F1 among qualifying challengers, with the original CV order for exact ties. Return the starter when none qualify. |

Bind each candidate's CV score to its on-time search evaluation or the
live starter receipt. Record each challenger's two score differences
from the starter and its gate decision. The shared provisional CV winner
and shared fallback behavior are the same for both rules. Use the
predeclared margin for every trial. Margin motivation (`benchmarks/results/fedot-diversity-shortlisting/finalist-choice-audit.md#next-test-at-330-seconds`)

#### Holdout seal and scoring

Freeze all 20 shortlist outcomes before reading either reserve partition.
After both rules select, freeze all 40 policy-trial outcomes, the common
search and confirmation evidence, and both best starters in one receipt.
Refit the distinct frozen winner and starter graphs once per dataset on
search plus reserved rows. Persist both datasets' terminal refit records
before either holdout feature read. Save both sets of predictions before
reading either holdout's labels. Report refits and holdout scoring outside
the 330-second allowance. Recompute weighted holdout F1 from saved
row-aligned predictions and labels within `1e-8`.

#### Paired analysis

For each dataset report both rules' mean and median holdout weighted F1,
and the mean and median of gated minus reserve-only F1 within each pair.
Report wins, ties within `1e-8`, losses and unavailable pairs. Report the
starter's holdout F1 as a descriptive reference. Report per trial whether
the gate blocked the reserve-only winner, which graph replaced it,
whether it returned the starter or used a fallback, and whether the two
frozen graphs produced the same holdout prediction vector. Report the
mean and median counts of search evaluations, distinct graphs and CV
vectors, and finalist fits and scores. Include cutoff timing and both
physical and policy totals.

For each complete cohort of ten pairs, compute a two-sided paired
bootstrap interval for mean F1 difference with 10,000 draws and seed
104729. Resample paired trials and whole holdout groups with the same
draws for both rules within each dataset. Adjust the two primary
contrasts at a 5% family-wise error rate, using tail probability
`0.05 / (2 × 2)` for each tail. An interval wholly above zero establishes
a reliable gain on that dataset, and one wholly below zero establishes
a reliable decrease. Intervals touching or crossing zero and incomplete
cohorts leave direction unestablished. A suite-wide gain requires an
adjusted positive result on both datasets. Ten trials per dataset share
one fixed holdout.

### Key entities

- A **paired trial** binds five search windows, one frozen shortlist,
  one common confirmation outcome and the two selection decisions.
- A **selection decision** records the original graph, CV and reserve
  evidence, gate eligibility and any shared fallback or unavailability.
- A **frozen selection** binds all decisions across both datasets and
  the shared starters to the holdout refits, predictions and scores.

## Success criteria

- **SC-001** Prove the 60- and 30-second cutoffs and live fold parity on
  both datasets. Replay each dataset's first search trial before expanding
  search, and its first confirmation before expanding confirmation.
- **SC-002** Replay all 100 physical search windows, 20 shortlist and
  confirmation outcomes and 40 policy-trial decisions. Verify identical
  inputs and fit counts for both rules, the fixed margin and the exact
  decision at its boundary.
- **SC-003** Verify both shortlist and holdout seals and the refit and
  prediction barriers. Recompute all reported F1, gate decisions and
  paired intervals from the frozen evidence.

## Assumptions

- Planning pins the dataset identities, partitions, folds, restart
  schedule and runtime fingerprints. The 0.010 margin is fixed now.
- The 20 shared trials allocate at most 1 hour 50 minutes of physical
  timed work before setup, cleanup and holdout scoring. The equivalent
  two-policy allowances total 3 hours 40 minutes.
