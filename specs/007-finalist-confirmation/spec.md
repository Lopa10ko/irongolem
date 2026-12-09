# Benchmark specification for finalist confirmation

- **Working branch** `feat/port-golem-optimiser`
- **Created** 2026-12-09
- **Status** Draft ready for planning

Test whether using 30 seconds to confirm finalists on reserved development
rows improves held-out weighted F1 after five 60-second graph searches. In
the previous benchmark, Rust explored almost twice as many graph IDs on
White Wine Quality, and its four winning graph IDs all produced the same
holdout predictions. The shared winner led on CV and finished below the
best starter on the holdout. [60-second benchmark](../006-fixed-time-benchmark/progress.md) ·
[GOLEM glossary](../../docs/GOLEM-GLOSSARY.md)

## User scenarios and testing

### Compare policies under the same time allowance (P1)

The maintainer compares finalist confirmation, current Rust search, and
native GOLEM on the same workload. Each timed policy has 330 seconds
per paired trial.

1. The confirmation policy completes five fresh 60-second Rust search
   windows, then gets 30 seconds for confirmation. Current Rust and GOLEM
   each get four 60-second searches and a 90-second fifth search.
2. A cutoff fixture demonstrates that each window counts startup and that
   a late or partial evaluation cannot enter selection. An independent
   replay accounts for the completed work, bounded cleanup and lack of
   overlap between timed stages.

### Confirm finalists and score the frozen choices (P1)

The researcher uses independent development rows to choose a graph, then
measures it on a fresh holdout.

1. A frozen shortlist contains up to three candidates with distinct CV
   prediction vectors and the best starter. Only the confirmation stage
   can read the reserved development partition. A replay reproduces the
   shortlist, the final choice and any fallback.
2. An altered shortlist blocks confirmation. An altered final selection
   blocks holdout scoring. A phase audit verifies all choices were frozen
   before the first holdout feature read and all predictions were saved
   before the first holdout label read.

### Compare quality and work completed (P1)

The report shows whether confirmation changes which graph wins and
whether that choice improves test F1.

1. For each dataset, the report gives the mean and median of each
   policy's held-out F1, paired F1 differences, and evaluation counts.
   It identifies where confirmation and CV alone chose different graphs.
2. Fixtures with ties, incomplete results and repeated evaluations
   reproduce the expected counts, medians and availability of comparisons.

### Edge cases

- A search can have zero on-time completions. Keep the terminal record and
  use the valid results from the other restarts. A search-only trial with
  no on-time completion has an unavailable winner.
- Fewer than three distinct challengers yields a shorter shortlist. A
  failed or late confirmation stays in the record and cannot replace a
  completed result.
- If the best starter has no valid confirmation score, use the
  provisional CV winner and flag the fallback. When neither score is
  available, record the final choice as unavailable.
- A timing violation makes the affected timed policy ineligible for
  paired comparisons. A failed holdout refit or prediction leaves the
  frozen graph in place and its test F1 unavailable.

## Requirements

### Functional requirements

| ID | Requirement | Acceptance evidence |
| --- | --- | --- |
| FR-001 | Pin two fresh tabular multiclass datasets, five search folds, a reserved development partition and an untouched holdout for each dataset before benchmark fitting. | Row and group audits prove distinct partitions and classes represented in each. Live direct FEDOT checks verify search fold parity and source row alignment. |
| FR-002 | Give the three timed policies 330 seconds each per trial, including startup, under matched worker and model thread limits. | A timing audit reproduces every window, on-time outcome and cleanup interval. The suite launches the full schedule after cutoff, parity and the first paired trial pass. |
| FR-003 | Build and freeze the finalists using only the on-time search results and starter check. Use the reserved development partition once per finalist to select the confirmation winner. | Replay reproduces shortlist order, exact prediction deduplication, confirmation rank and fallback. Early access, late scores and changed choices are covered by fixtures. |
| FR-004 | Freeze all effective winners, comparison choices and best starters before opening either holdout. | A suite receipt binds input pins and terminal records. Both datasets' terminal refit records precede the first test feature read, and both sets of predictions precede the first test label read. |
| FR-005 | Report weighted F1, completed work and prediction coverage per trial and across paired trials, with means and medians. | Independent recomputation agrees with F1, counts and paired summaries. Timeout, fallback and missing scores are visible. |

### Benchmark protocol

#### Data and resources

Use the same two datasets and partitions across the three timed policies
and the starter comparison. Plan for two previously unused datasets from
different domains. Within each dataset pin the search rows, reserved
development rows and fresh holdout rows. Keep dependent groups and exact
predictor duplicates within single partitions and within single search
folds. Use the five search folds to fit on four folds and score the fifth,
with predictions aligned by source row ID and pooled into weighted F1.
Search, starter selection and shortlist ranking use search rows only.

Keep the graph catalogue, six ordered starters, population, model
settings and fit seed from the fixed-time benchmark. Pin the workload
and software before any timed trial. Native GOLEM and both Rust policies
drive their own evolution. FEDOT fits and scores every candidate. Use
one CPU host, one evaluator worker and one model thread per timed stage.
[Reference workload and pins](../006-fixed-time-benchmark/plan.md)

#### Matched timing and selection

Run ten paired trials per dataset. Each trial has five preassigned
restart seeds shared by the three timed policies. Each restart starts
with the original starters and a fresh optimizer and evaluator. Use a
pinned order that rotates policy order across trials. Execute measured
work serially.

| Policy | Time per trial | How it selects the winner |
| --- | ---: | --- |
| Rust with finalist confirmation | Five 60-second searches plus 30 seconds | Highest weighted F1 on reserved development rows |
| Current Rust `distinct-v1` | Four 60-second searches plus one 90-second search | Highest pooled search CV F1 |
| Native GOLEM 0.5.0 | Four 60-second searches plus one 90-second search | Highest pooled search CV F1 |
| Best starter | Shared development reference | Highest pooled search CV F1 among the six fixed starters, with ties broken by starter order |

The 90-second fifth search continues the same run from its 60-second
checkpoint, so both search-only policies can spend the final 30 seconds
on evolution with five launches. Also keep each baseline's aggregate
300-second search checkpoint. The comparison with current Rust tests
the allocation of the final 30 seconds. GOLEM supplies the native
search reference.

Start each search clock immediately before launch. Deduct the wall time
spent preparing each shortlist from that trial's 30-second allocation,
then start the confirmation clock for the remaining allowance immediately
before launch. Charge startup, fitting, scoring and result exchange to
their window. Admit work strictly before cutoff and accept valid complete
results through cutoff. Preserve earlier results when interrupting work.
Record pauses between stages and bounded cleanup separately. Use pauses
for scheduling and cleanup only. Count held-out refits and scoring
separately.
[Fixed-time cutoff contract](../006-fixed-time-benchmark/contracts/timed-benchmark.md)

Choose the best starter using the independent check on search folds.
The timed restarts evaluate their own starters within their window. For
both search-only policies and the provisional Rust CV winner, rank
all complete CV evaluations by pooled weighted F1 across the trial,
breaking exact ties by restart order and then submission order.

#### Confirm the finalists

For each confirmation trial, take the highest-ranked graph in each
group with exactly the same row-aligned CV prediction vector. Exclude
the best starter's vector from challenger slots and select the first
three remaining representatives in CV rank order. Include the best
starter once. Bind the provisional CV winner and all shortlisted graph
IDs to the search and partition records. Before opening any reserved
rows, complete all timed searches across the suite and freeze all
shortlists. Shortlist computation and confirmation together still have
at most 30 seconds per trial. If shortlist preparation exhausts the
allowance, record unavailable confirmation scores and use the CV fallback.
A preflight using separate rehearsal data verifies this allowance can
cover the starter and three finalists, including startup.

Fit each shortlisted graph from scratch on all search rows and score
it once on the reserved development rows. Score the starter first,
then the challengers in shortlist order. Among on-time results, choose
the highest weighted F1 when the starter has a valid score. Break exact
ties in favor of the starter, then by shortlist order. If the starter
score is unavailable, apply the recorded CV fallback. Use the frozen
shortlist for the entire confirmation stage.

#### Seal and score the holdouts

Bind both datasets' partitions, terminal records, both starter choices,
all final winners or unavailable outcomes, and the provisional Rust
CV winners in one suite receipt. Include the provisional winner as a
descriptive comparison from exactly the same five searches. Refit each
distinct frozen graph on all development rows, including the reserved
partition, before reading the first holdout feature file. Retain
terminal refit outcomes for both datasets. Persist predictions for
both datasets before reading any holdout labels. Verify the receipt
and input fingerprints before test access.

#### Compare paired trials

Report per-restart counts and per-trial totals, including admission,
valid completed evaluations, distinct graph IDs, exact distinct CV
prediction vectors, fitness reuse, and failed, partial or late work.
Deduplicate graph IDs and CV vectors across a trial's restarts for
distinct counts. Report confirmation completions out of shortlisted
graphs, including the starter, and record fit work in each stage. Count
confirmation evaluations separately from five-fold search evaluations.

For each dataset report mean and median per-trial counts and holdout
weighted F1 on the 0–1 scale. Compute and summarize the differences
within each paired trial, and report wins, ties within `1e-8`, losses
and unavailable outcomes. The primary contrasts are confirmation
minus current Rust, GOLEM and the best starter. Include the descriptive
paired difference against the provisional Rust CV winner. The paired
trial is the unit of replication.

For each complete cohort of ten pairs, report two-sided, paired
bootstrap intervals for mean F1 differences. Use 10,000 draws with
seed 104729 and shared resampling of paired trials and held-out units
across contrasts. Use whole groups for grouped data and rows within
class otherwise. Adjust the six primary comparisons across both
datasets at a 5% family error rate with a percentile tail probability of
`0.05 / (2 × 6)`. A reliable gain requires the adjusted interval to lie
strictly above zero. A suite-wide claim requires gains on both datasets.
Intervals crossing or touching zero, or incomplete cohorts, leave the
direction unestablished.

### Key entities

- A **paired trial** records the five shared search seeds, timed
  results and final choices for one dataset.
- A **finalist shortlist** binds the graph IDs and their ordering to
  the on-time CV results, the provisional winner and the best starter.
- A **frozen selection** binds both datasets' input pins and terminal
  choices to the holdout scores.

## Success criteria

- **SC-001** Cutoff fixtures verify the 60-, 90- and 30-second windows.
  Live search-fold parity and a first paired trial pass on both
  datasets before the remaining schedule runs.
- **SC-002** All 60 timed policy trials have terminal records.
  Independent replay reproduces every trial's evaluation counts,
  shortlist, confirmation outcome and final choice.
- **SC-003** The suite receipt predates holdout access. The refit and
  prediction barriers pass on both datasets, and independently
  recomputed weighted F1 agrees within `1e-8`.
- **SC-004** The report provides mean and median evaluation counts and
  F1 for both datasets, paired contrasts, and the outcome of the
  predeclared reliability rule.

## Assumptions

- The planned workload uses two new datasets and ten paired trials per
  dataset. Planning pins dataset identities, partition sizes,
  assignments, model settings, seed schedule and cleanup tolerance.
- Current Rust refers to the fixed-time `distinct-v1` policy. The
  Python references are GOLEM 0.5.0
  `2ee6d82b9e4846598020e39d5f052bef2669a7e7` and the FEDOT 1.0.0
  refactor snapshot `d1875e7a1ba49c94d13c51d97ec78829bf459ca8`.
- The full schedule allocates 5 hours 30 minutes of timed work before
  setup, bounded cleanup and held-out scoring. Confirmation uses the
  current mutation and inheritance policy, so the experiment tests
  selection under the stated time allocation.
