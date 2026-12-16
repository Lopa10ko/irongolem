# Benchmark specification for diversity-aware shortlisting

- **Working branch** `main`
- **Created** 2026-12-09
- **Status** Ready for planning

Test whether using CV prediction disagreement to choose two finalists
improves the graphs that Rust selects at the same 330-second budget.
In benchmark 007, all three CMC challengers made identical predictions
on the reserved rows in every trial. On Deterding Vowel, the two selected
challenger graphs produced the same holdout predictions and both trailed
the starter. Finalist choices audit (`benchmarks/results/fedot-finalist-confirmation/finalist-choice-audit.md`) ·
[Benchmark 007 protocol](../007-finalist-confirmation/spec.md) ·
[GOLEM glossary](../../docs/GOLEM-GLOSSARY.md)

## User scenarios and testing

### Compare shortlist rules given the same search results (P1)

1. Both confirmation policies see the exact same five on-time Rust search
   records. The benchmark gives each policy a separate 30-second allowance
   to build its shortlist and confirm its finalists.
2. A fixture with exact duplicates, near-duplicate CV predictions and
   an equally diverse pair of candidates reproduces each shortlist in
   evaluation order. The diversity-aware rule keeps the starter and CV
   leader, then uses CV prediction disagreement to fill the remaining slots.
3. Independent replay accounts for each measured window, including
   startup, incomplete work, process cleanup and the controls' fifth-window
   60-second checkpoints.

### Confirm choices while both holdouts stay sealed (P1)

1. The suite freezes all shortlists before either reserved development
   partition can be opened. It freezes both starters and all policy-trial
   outcomes before either holdout feature or label file can be opened.
2. A changed shortlist blocks confirmation. A changed final choice blocks
   holdout access. Both datasets' refit records precede either feature read,
   and both sets of saved predictions precede either label read.

### Measure diversity, work completed and holdout quality (P1)

1. The report shows whether the rule produced more distinct reserve
   prediction vectors and whether its frozen winners beat the existing
   shortlist, current Rust, native GOLEM and the best starter.
2. An independent replay reproduces per-trial counts, mean and median
   F1, paired differences and the predeclared reliability decisions,
   including incomplete trials.

### Edge cases

- A trial with few eligible challenger vectors uses a shorter shortlist.
  A search window with zero on-time evaluations contributes an empty
  record. A search-only policy with no on-time evaluation has an
  unavailable winner.
- Shortlist construction, fit or score can run out of time. Keep
  completed on-time outcomes and record failed, partial and late work.
  Without a complete on-time shortlist, skip confirmation. Without a
  valid confirmation score for the starter, use the shared provisional
  CV winner and flag the fallback. Without either choice, record an
  unavailable winner.
- A timing violation makes the affected policy-trial outcome ineligible
  for quality comparisons. An invalid shared search window affects both
  confirmation policies. A failed holdout refit or score leaves the
  original frozen choice in place and its holdout F1 unavailable.

## Requirements

### Functional requirements

| ID | Requirement | Acceptance evidence |
| --- | --- | --- |
| FR-001 | Use two previously unused tabular multiclass datasets with frozen, group-aware search folds, reserved rows and holdouts. | Recompute pinned row assignments and group boundaries. Verify class support and live FEDOT fold parity before measuring search. |
| FR-002 | Match the four timed policies at 330 seconds per trial on the same host and resources. | Replay shared search records, separate confirmation allowances, current Rust and GOLEM windows, operation timestamps and cleanup. |
| FR-003 | Reproduce both shortlist rules and the common confirmation selection from on-time evidence. | Replay CV ranking, exact vector deduplication, disagreement ranking, tie resolution, confirmation and fallback. |
| FR-004 | Freeze both shortlists and final choices at their suite-wide data access gates. | Tamper and early-access checks exercise both datasets. Phase records establish the shortlist, final freeze, refit and prediction order. |
| FR-005 | Measure distinct predictions and held-out weighted F1 against the four comparators. | Recompute counts, means, medians, paired effects, uncertainty and reliability from saved records. |

### Benchmark protocol

#### Fresh splits and fixed workload

Use two datasets from different domains that irongolem has not previously
used for tuning or measurement. Each dataset must provide a defensible
observation group, such as a subject or acquisition batch. Keep groups
and exact predictor duplicates together across partitions and across
validation folds. If a duplicate bridges source groups, keep the linked
groups together when splitting and resampling. Use five search folds and
preserve any publisher holdout boundary that meets these rules. Require
all target classes in each partition and validation fold. Pin source
hashes, group definitions, row assignments and the five folds before any
benchmark fitting. Use more than two independent groups in each reserved
partition and holdout. Planning records the group counts and rationale.

Use the graph catalogue, six ordered starters, fitting seed, optimizer
settings and pinned FEDOT and GOLEM revisions from benchmark 007. Rust
and native GOLEM drive their respective searches. FEDOT fits and scores
every candidate. Use one host, one evaluator worker and one model thread
and run the measured stages serially. [Reference pins](../007-finalist-confirmation/plan.md#technical-context)

#### Matched budget and controls

Use ten paired trials per dataset. Pin five restart seeds per trial,
shared across policies. Each search window starts with the original
starters and a fresh optimizer and evaluator. Rotate search-block order
and balance confirmation-policy order within each dataset. Freeze the
schedule before measuring.

| Policy | Allowance per trial | How it chooses the winner |
| --- | --- | --- |
| Rust, diversity-aware shortlist | Five 60s searches + 30s | Best weighted F1 among confirmed finalists |
| Rust, existing shortlist | Same five 60s searches + its own 30s | Best weighted F1 among confirmed finalists |
| Current Rust `distinct-v1` | Four 60s searches + one 90s search | Best pooled search CV weighted F1 |
| Native GOLEM 0.5.0 | Four 60s searches + one 90s search | Best pooled search CV weighted F1 |
| Best starter | Shared development reference | Best pooled search CV weighted F1 among the six starters, with ties by starter order |

Measure the confirmation policies' common Rust search block once per
trial. Both policies receive the same frozen results and are each charged
its full 300-second allowance in the policy comparison. Report shared
search work once in suite physical totals. Run the two 30-second
allowances separately with fresh evaluators. Each includes its own
shortlist construction, launch, fitting, scoring and result exchange.
Time left in one allowance cannot be transferred. The search-only
controls each run their own block. Each fifth run continues through
90 seconds, with a 60-second checkpoint for comparison at 300 seconds.

Charge startup from launch. Admit work strictly before the cutoff and
accept complete results through it. Record scheduling pauses and bounded
cleanup separately. Use the existing cutoff contract. [Timing contract](../006-fixed-time-benchmark/contracts/timed-benchmark.md)

#### Shortlist and confirmation rules

1. Rank complete on-time evaluations from the shared Rust searches by
   pooled CV weighted F1, highest first, then by restart and submission
   order. Record the first graph as the provisional CV winner. Compare
   prediction vectors in source row order across all five folds. For
   each distinct vector, retain its highest-ranked graph. Exclude the
   starter's vector from the challenger pool.
2. The existing rule takes the first three challengers in that ranking.
   The diversity-aware rule takes the highest-ranked challenger and
   considers only the first ten distinct challengers, including that
   leader, for the remaining slots. Choose each next graph by maximizing
   its minimum disagreement with the starter and any challengers already
   chosen. Disagreement is the fraction of search rows with different
   predicted labels. Break equal disagreements by the original CV rank.
   Stop after selecting three challengers or exhausting the pool.
3. In both policies the starter is first and the chosen challengers are
   evaluated in original CV rank order. Fit each finalist once on all
   search rows and score it on the reserved development rows. Among
   valid on-time scores, choose the highest weighted F1, then prefer the
   starter and the earlier challenger in CV rank order for exact ties.
   The fallback and missing-score rules apply equally to both.

A diversity-aware shortlist can favor a graph with lower CV F1 within its
candidate pool. Record the candidate ranks, disagreements and CV scores
for replay. Use the same confirmation selection in both policies. Freeze
all 40 shortlist outcomes before either reserved partition is opened.

#### Freeze final choices before test scoring

Bind the splits, policy pins, both starters, all 80 timed policy-trial
outcomes and the shared provisional CV choices in a suite-wide receipt.
Refit the distinct frozen graphs on search plus reserved rows. Persist
terminal refit records for both datasets before reading either holdout's
features. Save both sets of holdout predictions before reading either
holdout's labels. Report refit and test scoring work separately from the
timed allowances. Check holdout F1 from the saved labels and row-aligned
predictions to within `1e-8`.

#### Reporting and interpretation

Report per-trial and per-dataset mean and median weighted holdout F1,
completed search evaluations, distinct graphs and distinct CV vectors.
Include admissions, reuse, partial and late work, timings and fit counts.
For each confirmation policy report the size of the shortlist, pairwise
CV and reserve disagreement, distinct on-time reserve vectors, completed
confirmation evaluations, and how often the starter was selected or CV
fallback used. Summarize counts and per-trial minimum and median pairwise
disagreement by mean and median. Count a graph or vector once across a
trial's restarts for distinct totals. Show how many prediction vectors
reached the holdout across trials so repeated predictions are visible.

For each dataset report the diversity-aware policy's paired F1 differences
against the existing shortlist, current Rust, GOLEM and the best starter.
Give mean and median differences and counts of wins, ties within `1e-8`,
losses and unavailable pairs. Keep the shared provisional CV winner as a
descriptive comparison. Report paired reserve diversity for trials in
which both policies scored their complete shortlists of equal size.
Report diversity, completed slots and failures for every trial so
missing evaluations are visible.

For each complete cohort of ten pairs, compute a two-sided paired
bootstrap interval for mean F1 difference using 10,000 draws and seed
104729. Resample paired trials and whole holdout groups, with the same
draws reused across contrasts within a dataset. Adjust the eight primary
contrasts across both datasets at a 5% family-wise error rate, using
each tail probability `0.05 / (2 × 8)`. An interval wholly above zero
establishes a reliable improvement for that dataset and comparator.
A suite-wide improvement over a comparator requires this result on both
datasets. An interval wholly below zero establishes a reliable decrease.
Intervals that touch or cross zero and incomplete cohorts leave direction
unestablished. Use the existing shortlist contrast to judge the shortlist
change. Interpret the other three contrasts individually. The ten trials
on one split share its holdout.

### Key entities

- A **paired trial** binds a dataset, restart schedule, shared Rust
  search block, two search-only blocks and four timed policy outcomes.
- A **shortlist** binds the best starter, ordered challenger graph IDs,
  provisional CV winner and charged preparation time to the shared block.
- A **frozen selection** binds the completed or unavailable choices for
  both datasets to the refits, holdout predictions and scores.

## Success criteria

- **SC-001** Verify live cutoff at 60, 90 and 30 seconds. On both
  datasets pass live fold parity and independently audit the first
  paired search trial before running the remaining search windows.
- **SC-002** Replay all 300 physical search windows and 40 measured
  confirmation outcomes. Verify both first-trial confirmation pairs
  after the shortlist freeze and before expanding confirmation.
- **SC-003** Verify the complete freeze and holdout access sequence.
  Independently recompute holdout F1 and all report statistics. Report
  whether the rule increased distinct reserve predictions and met the
  reliability criterion, including any result below a comparator.

## Assumptions

- The candidate pool size of ten is fixed for this benchmark. The plan
  pins the two source datasets, their split manifests and the run order.
- The experiment tests the shortlist rule under benchmark 007's model
  catalogue, evolution, confirmation scoring and winner selection.
- Across both datasets, the policy allowances sum to 7 hours 20 minutes.
  With the common search measured once, the physical allocation is
  5 hours 40 minutes before setup, cleanup and holdout scoring.
