# Blocked-promotions benchmark contract

Select the `blocked_promotions` profile in
`benchmarks/fedot_pilot/finalist_benchmark.py` with
`--pins benchmarks/010-blocked-promotions/data`. Use the source index and
hashed policy to bind the dataset order, group assignments, fold pins,
runtime, catalogue, executable and harness. The suite, driver,
supervisor and evaluator must agree on the profile. The policy stores
`cv_margin` as the string `"0.010"`.

## Commands and stage receipts

Every command takes `--suite DIR` and `--pins DIR`. The table lists its
additional inputs and the evidence required before the next stage.
Keep one suite lock across timed work and cleanup. Resume from
verified completed records with the same identities and inputs.

| Command | Additional inputs | Acceptance evidence |
| --- | --- | --- |
| `prepare` | `--source-dir`, `--rust-binary`, `--reserve-root`, `--holdout-root` | Verify both downloads and byte-for-byte split replay before staging. Persist the policy, catalogue, development manifests and preparation evidence. Stage search, reserve and holdout files in their designated roots. |
| `search` | `--trial 1..10`, `--rust-binary`, `--fedot-root`, `--golem-root` | Require live fold parity and both starter receipts. Admit five physical `shared` 60-second windows per dataset and trial, serially on the pinned host. Require the paired trial 1 audit for later trials. |
| `audit-search` | `--through-trial 1\|10` | Independently replay the planned schedule, host, deadline, cleanup and journal fingerprints. Check exact validation row IDs and weighted F1 provenance. The first audit covers 10 windows, and the final one covers 100. |
| `freeze-shortlists` | None | Verify the completed search audit. Build and replay 20 charged shortlist outcomes. Each binds the original and final order, candidate CV evidence, construction charge, substitution status and five search digests. Both datasets' outcomes enter one `shortlists.json` receipt. |
| `confirm` | `--trial 1..10`, `--reserve-root`, `--fedot-root`, `--golem-root` | Verify the joint shortlist receipt and resolve the expected reserve path before a read. Use one evaluator per dataset and trial for the remaining allowance. Later trials require both first confirmation audits. |
| `audit-confirm` | `--through-trial 1\|10` | Reconcile the shortlist charge, evaluator grant, reserve access time, admissions, fits, aligned reserve scores and cleanup. The first audit covers both trial 1 outcomes. The final audit accounts for 20 terminal outcomes and rejects extra or relabelled journals. |
| `freeze` | None | Replay both rules for each trial, verify the shared shortlist and confirmation digests and freeze all 40 decisions and both starters in `selection.json`. |
| `compare` | None | Verify and rederive the frozen choices and report the paired development evidence in `comparison.md`. This is the final command for the profile. |

`prepare` is the only command for this profile that accepts a holdout
root or source directory. Use separate resolved source, suite, reserve
and holdout roots with no nesting. Bind the staged reserve root and
file fingerprints to the preparation evidence. Reject a changed reserve
root or redirected reserve file before access. Measured search receives
only its development input. Workers verify the expected profile,
dataset, trial, final shortlist and joint receipt before opening a
reserve file. A missing or changed outcome for either dataset blocks
reserve access for both.

The legacy `score` command rejects `blocked_promotions` before any
holdout path is resolved or any scoring artifact is read. Include a
test with a valid-looking frozen receipt and planted scoring artifacts,
and synthetic attempted opens for both holdout file types.
`freeze` and `compare` require neither root and read saved evidence
only. Acceptance verifies that both holdouts stayed sealed from
preparation through completion and that no `test-refits.json`,
`test-predictions.json` or `test-results.json` was produced.

## Shared shortlist and confirmation

Build the original 009 diversity-aware shortlist from valid on-time
search results and the live starter. Rank one representative per
distinct row-aligned CV prediction vector by unrounded pooled weighted
F1, then restart and evaluation order. Exclude the starter vector.
If the original shortlist has four graphs and all three challengers
clear the margin, substitute the highest-ranked candidate from the
whole ranked pool whose CV F1 is strictly below
`starter_cv - 0.010`. The replacement's graph and CV vector are
distinct from every retained finalist. Displace the lowest-ranked
shortlisted challenger and preserve starter-first, then CV-rank order.
Preserve the original shortlist when it is short, already contains a
below-margin challenger or has no eligible replacement. Record the
threshold and enough score, rank and prediction evidence to replay
either outcome. Use exact decimal comparison of unrounded stored
scores throughout. Equality clears the margin.

The allowance covers both shortlist construction and confirmation. If
confirmation launches, `shortlist_ns + granted_confirmation_ns` equals
`30_000_000_000`. Follow the
[monotonic cutoff and release contract](../../006-fixed-time-benchmark/contracts/timed-benchmark.md).
Work is admitted strictly before cutoff and valid complete results are
accepted through cutoff. Record a terminal zero-fit outcome when no
complete on-time shortlist record exists or the grant is exhausted.
Fit on the search rows and score on the separate reserve rows. Admit
each finalized graph at most once in the frozen order, up to four total.
A failed or late result stays in the ledger with its timing and work
status. Both selectors cite the same measured journal and receive the
same 330-second allocation. The physical totals count the work once.

## Paired decisions and reporting

With valid confirmation timing and a valid starter reserve result, the
reserve-only winner is the highest valid reserve scorer. Exact ties
prefer the starter, then challenger CV rank. The CV-gated winner is the
highest valid reserve scorer among challengers who clear the CV margin
and strictly beat the starter on reserve. Use the same challenger tie
order, and choose the starter when none qualifies. With invalid
confirmation timing or no valid starter reserve score, both decisions
use the same provisional CV winner from valid on-time search evidence
or become unavailable if that winner is missing. Any invalid shared
timing excludes the pair from scored comparisons and remains visible.

A block occurs only when a timing-valid pair has a valid starter
reserve score, a reserve-only winner below the CV margin and a
different CV-gated winner. Report counts for all 10 scheduled trials
per dataset and 20 in total. Record below-margin candidates available
from search, shortlisted, scored on reserve, beating the starter and
winning under reserve-only before the block. The last two stages
require valid pair timing and a valid starter reserve score. Separate
substituted candidates from those already present on the original
shortlist. Identify each replacement choice as the starter or another
challenger. Include invalid timing, unavailable outcomes, shared
fallbacks, unchanged decisions and both starter-choice counts.

Use all scheduled trials for the primary block frequency. Show every
conditional denominator and mark a zero-denominator rate unavailable.
For each dataset report both rules' mean and median reserve weighted F1
and the mean and median of paired `CV-gated − reserve-only` reserve
differences over valid scored pairs with a valid starter reserve result.
Include zero differences when both rules choose the same graph.
Reconcile search evaluation and distinct graph and prediction counts,
finalist fits and scores, per-policy allocation and physical totals.
Keep zero-block outcomes and finish with the holdouts sealed.
