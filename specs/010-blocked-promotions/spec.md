# Benchmark specification for blocked promotions

- **Working branch** `main`
- **Created** 2026-12-10
- **Status** Ready for planning

Measure how often the 0.010 CV quality gate blocks a reserve-only winner
when both selectors use the same shortlist with up to one substitution.
In benchmark 009 every top-ten challenger slot cleared the margin.
Every trial had below-margin CV prediction vectors farther down the
ranking. This benchmark gives one of those challengers a chance to win
on reserve and ends with both holdouts sealed.
[Benchmark 009](../009-cv-quality-gate/spec.md) ·
Margin audit (`benchmarks/results/fedot-cv-quality-gate/cv-margin-audit.md`) ·
[GOLEM glossary](../../docs/GOLEM-GLOSSARY.md)

## User Scenarios & Testing

### Substitute one challenger using search CV (P1)

Replay a five-window search archive with a full original shortlist that
clears the margin. When the best distinct below-margin challenger is
ranked outside the top ten, substitute it for the lowest-ranked
shortlisted challenger. Retain the starter and the other two challengers.
Check the exact threshold and its adjacent lower stored value, a
shortlist that already contains a below-margin challenger, and an
archive with no such vector.

### Compare both rules on shared fits (P1)

Score the shared finalists on reserve within the 30-second allowance
after charging shortlist construction. In a fixture where a below-margin
finalist wins on reserve, reserve-only selects it and the CV gate selects
the next eligible finalist or the starter. In a second fixture where the
below-margin finalist loses on reserve, both rules keep the same winner.
Both rules cite the same five search records and confirmation ledger.

### Freeze both choices with sealed holdouts (P1)

A missing or changed shortlist on either dataset blocks reserve access
for the whole suite. At completion, both datasets have their starters
and all 40 decisions frozen, with all holdout feature and label files
still sealed. A synthetic attempted-read check rejects access to both
holdout feature and label files. Replay the blocked-promotion counts,
shared work and descriptive reserve scores from the saved evidence.

### Edge Cases

- A short or empty original shortlist retains its available candidates.
  A full shortlist already containing a below-margin challenger is
  retained. A score exactly on the CV threshold passes and is ineligible
  for the substitute slot.
- Failed, incomplete or late evaluations cannot supply a valid score.
  Construction that produces no complete on-time shortlist record
  ends with zero reserve fit attempts. With a valid starter reserve
  score, both rules consider only on-time valid reserve results.
- If the starter has no valid reserve score, both rules use the shared
  provisional CV winner from valid on-time search results. If the
  provisional winner is unavailable, record two unavailable choices.
  Invalid confirmation timing uses the same fallback. A timing violation
  in shared search or confirmation makes the pair ineligible for scored
  comparisons. Preserve its terminal records and work counts.
- Zero observed blocks completes the protocol. Preserve the predeclared
  margin, folds and seeds for every trial, including trials that yield
  no available below-margin candidate or no eligible reserve score.

## Requirements

### Functional Requirements

| ID | Requirement | Acceptance evidence |
| --- | --- | --- |
| FR-001 | Use two fresh group-aware datasets with pinned search folds, reserved development rows and separate sealed holdouts. | Recompute both split assignments before fitting. Verify group boundaries, class coverage and live fold parity. |
| FR-002 | Apply the one-slot rule at the exact 0.010 margin to valid search results only. | Replay the original and final shortlists, including prediction identities, CV ranks, the threshold and the displaced graph when there is a substitution. |
| FR-003 | Give both rules one physical 5×60s search and one 30s shortlist and confirmation allowance per paired trial. | Both decisions refer to the same five search records, final shortlist, confirmation ledger and fit counts. Verify budget charges, cutoff and release. |
| FR-004 | Replay reserve-only and CV-gated selection against the same valid reserve results. | Deterministic fixtures cover a blocked winner, an unblocked winner, ties, fallback and unavailable choices. |
| FR-005 | Require the suite-wide shortlist receipt before any reserve read. Freeze all decisions and both starters while both holdouts remain sealed. | Missing or modified evidence from either dataset blocks the next phase. Access records show reserve access followed the joint shortlist freeze and both holdouts stayed sealed from staging through completion. |
| FR-006 | Report how often the gate blocks promotion and how the two rules differ on reserve. | Independent replay reproduces counts, paired reserve F1 summaries, time and evaluations from development evidence alone. |

### Benchmark Protocol

#### Fresh splits and fixed workload

Use two previously unused tabular classification datasets with defensible
observation groups. Keep each group and any groups linked by exact
predictor duplicates together across partitions and folds. Each dataset
has five group-disjoint search folds, a reserve and a holdout, with every
class represented in each partition and validation fold. Require at least
three effective groups in each reserve and holdout. Select the datasets
by provenance, group structure and class support. Pin the source,
assignments, restart seeds and selection protocol before fitting. Keep
the pins fixed regardless of reserve outcomes.
[Group-aware workload in benchmark 009](../009-cv-quality-gate/spec.md#fresh-splits-and-fixed-workload)

Run ten paired trials per dataset with the pinned graph catalogue,
search policy, six starters and evaluator workload from benchmark 009.
Select the best starter by pooled search CV weighted F1 before measured
search, breaking exact ties by the existing starter order. Run five
60-second searches per trial with fresh initial populations and the
preassigned restart seeds. Verify cutoff and live fold parity before
search. Verify both trial 1 search blocks and both trial 1 confirmations
before expanding their respective phases.

#### One-slot substitution

Rank the distinct, row-aligned search CV prediction vectors across all
five windows by pooled weighted F1. Exclude the starter's vector. Use
the highest-ranked representative of each vector, breaking CV ties by
restart order and then evaluation order. Only valid on-time search
evaluations can supply a representative.

Build the benchmark 009 diversity-aware shortlist first. It contains
the starter and up to three challengers from the top ten distinct CV
vectors. If the shortlist is full and every shortlisted challenger
clears the margin, find the highest-ranked distinct challenger whose CV
F1 is strictly below `starter_cv - 0.010` across the full ranked pool.
Replace the lowest-ranked shortlisted challenger with that graph, if
available. The retained graphs and their CV prediction vectors must
remain distinct from the replacement. Keep the starter first and the
challengers in CV rank order. Record the original shortlist, the final
shortlist and the reason for substituting or keeping it.
[Original diversity-aware rule](../009-cv-quality-gate/spec.md#shared-330-second-allowance)

Use unrounded stored scores and exact decimal comparison at the
threshold. A CV deficit of exactly 0.010 qualifies for the gate.
Only a deficit strictly greater than 0.010 qualifies for substitution.

#### Shared 30-second confirmation

Freeze all 20 shortlist outcomes before reading either reserve. The
30-second allowance covers original shortlist construction,
substitution, evaluator startup, fitting, scoring and result exchange.
Deduct the shortlist charge from the evaluator's launch allowance.
Fit each finalist at most once on all search rows and score it on the
reserve. Each trial has up to four fit attempts and one terminal
confirmation ledger, including when it launches zero fits. Admit work
strictly before cutoff and accept valid complete outcomes through
cutoff. Failed and partial work consumes the assigned allowance.
[Cutoff contract](../006-fixed-time-benchmark/contracts/timed-benchmark.md)

| Rule | Choice with valid confirmation timing and a valid starter reserve score |
| --- | --- |
| Reserve-only | Select the largest valid on-time reserve F1. For ties, prefer the starter, then the earliest challenger in CV rank order. |
| CV-gated | Select the largest valid on-time reserve F1 among challengers whose CV F1 is at least `starter_cv - 0.010` and whose reserve F1 strictly exceeds the starter's. Break challenger ties by CV rank order. Choose the starter if none qualify. |

A blocked promotion occurs in a timing-valid pair when the reserve-only
winner falls strictly below the CV threshold and the gate selects a
different graph. The replacement choice may be the starter or another
challenger. Both selectors replay the same completed results and use
the same fallback.

#### Frozen choices and comparison

After staging, search, confirmation and reporting receive access to
development partitions only. Freeze the two starters and all 40
selection outcomes in a single receipt that binds the margin, the
shortlists and the common evidence. The benchmark ends at that freeze
and development-only replay. Both holdouts remain sealed after
completion. The report uses reserve scores, which were used for
selection. Holdout quality remains unmeasured.

For each dataset and for the suite, report counts over all scheduled
trials through these steps:

1. At least one below-margin CV vector in the valid search results.
2. At least one below-margin finalist on the final shortlist.
3. At least one below-margin finalist with a valid on-time reserve score.
4. At least one below-margin finalist that strictly beats the starter on reserve.
5. The reserve-only winner is blocked, with the replacement graph identified.

Distinguish substitutions from below-margin finalists present in the
original shortlist. Count steps 4 and 5 only for timing-valid pairs with
a valid starter reserve score. Also report valid timing, valid starter
reserve scores, shared fallbacks, unavailable pairs, and both selectors'
starter choices. Include the denominator for every conditional rate
and mark rates with an empty denominator unavailable. Use all scheduled
trials for the primary block frequency. Retain the per-trial rows even
when the effect is zero or an outcome is unavailable.

On each dataset report both rules' mean and median reserve weighted F1
and the mean and median paired difference, CV-gated minus reserve-only.
Include all valid pairs with both selected reserve scores available and
a valid starter reserve score. A shared winner contributes zero. Keep
fallback and invalid timing counts visible outside the scored sample.
Report search evaluations and distinct graphs and CV vectors, finalist
admissions and scores, and the 330-second allocation per trial.
Count each common fit once in physical totals and credit both policies
with the same work.

### Key Entities

- A **paired trial** binds five search windows, one ordered finalist
  shortlist, one shared confirmation ledger and two decisions.
- A **shortlist outcome** identifies the original and final graphs,
  their CV evidence, any substitution and the construction charge.
- A **frozen selection** binds all decisions across both datasets to
  the two starters and the shared evidence while both holdouts stay sealed.

## Success Criteria

- **SC-001** Prove the inclusive 0.010 boundary and deterministic
  substitution of at most one graph. Fixtures cover a substituted
  challenger winning and losing on reserve, a preexisting below-margin
  finalist, and a shortlist with zero eligible replacements.
- **SC-002** Replay 100 physical search windows, 20 terminal shortlist
  outcomes, 20 terminal confirmation outcomes, and 40 decisions. Verify
  exactly five 60-second grants and one 30-second allowance per trial,
  with up to four finalist fit attempts and identical evidence for both
  selectors.
- **SC-003** Prove that all shortlist outcomes were frozen before either
  reserve read and both holdouts remained sealed through the entire
  benchmark. Replay both starters and all decisions from saved evidence.
- **SC-004** Recompute the blocked-promotion counts and descriptive
  paired reserve statistics, including all scheduled pairs and their
  statuses. Keep results with zero blocked promotions.

## Assumptions

- Planning chooses and pins the exact datasets and assignments. The
  fitter, cutoff rules and single-worker workload follow benchmark 009.
- The 20 paired trials allocate at most 6,600 seconds of physical timed
  work before setup, cleanup and untimed replay. Both selectors receive
  the same 330-second allowance per trial.
- The comparison estimates how often this gate changes a decision under
  the shared substitution rule. A separate, explicitly authorized
  holdout evaluation would be needed to estimate its effect on
  generalization.
