# Feature specification for a fixed-time Rust and GOLEM benchmark

- **Working branch** `feat/port-golem-optimiser`
- **Created** 2026-12-08
- **Status** Draft ready for planning

Give the Rust and native GOLEM optimizers the same wall-clock budget.
Measure how many individuals each can evaluate, how many distinct
graphs it reaches, and the held-out weighted F1 of the graph it can
select in that time. Compare both winners with the best starter on
fresh sealed holdouts. [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md) ·
[Audit of the 300-fit benchmark](audit.md)

On the previous workloads, extra graph IDs yielded much less additional
variety in out-of-fold predictions. Rust finished the 300-fit budget
faster on both datasets. The fixed-time experiment measures graph
throughput and test quality directly under a shared deadline.
[Previous benchmark](../005-rust-search-policy/progress.md)

## User scenarios and testing

### Compare completed evaluations at equal wall-clock time (P1)

A maintainer runs both drivers on the same pinned workload and a common
deadline. The report shows how many individuals and distinct graphs
were scored in time.

1. Give both drivers 60 seconds per run on the same host, with one CPU
   evaluator worker and one model thread. Start the clock immediately
   before launching the driver, with the pinned inputs ready.
2. Count completed evaluations that supplied valid fitness to the
   driver by the deadline. Include repeated graph IDs in the total
   when they were fitted again. Count each canonical ID once in
   distinct coverage. Show reused fitness and incomplete work separately.
3. Prove the deadline with a controlled evaluator that returns results
   before, at and after it. An in-flight evaluation cannot extend the
   budget or change the selected graph after the deadline. Preserve the
   prefix of on-time results and the terminal cause.

### Select winners and score both fresh holdouts (P1)

The researcher compares the best result each driver could select by
the deadline with the other driver's result and the best starter.

1. Verify live fold parity and row alignment on both development
   partitions. Establish the shared best starter from the six fixed
   starters using development folds before the timed schedule.
2. Choose each run's winner from its completed evaluations by pooled
   out-of-fold weighted F1. Record a terminal outcome for every run.
   Freeze both starters and all 40 scheduled outcomes together.
3. Complete both datasets' refits before the first test-feature read.
   Save both sets of predictions before the first test-label read.
   Reject changed runs, settings, splits or choices before test access.

### Interpret throughput and quality together (P1)

The researcher can see which driver completed more work, how much of
that work covered new graphs, and how the chosen graphs performed.

1. Report paired totals, distinct graph counts and best pooled CV F1 at
   15, 30, 45 and 60 seconds. Include distinct out-of-fold prediction
   vectors for the completed evaluations as a development diagnostic.
2. Report test F1 differences for each frozen pair and against the
   common starter. Summarize uncertainty for the three contrasts on
   each dataset. The report can show higher throughput and tied or
   inconclusive test quality.
3. Exercise comparison fixtures with equal scores, a clear gain, a
   clear loss and a missing winner. The report preserves observed work
   and shows which quality comparisons are unavailable.

### Edge cases

- Startup or the initial evaluations can use the entire deadline. A
  run with zero valid completed evaluations has zero completed count
  and an unavailable winner. A run with some scored starters can
  select among them.
- A repeated graph may consume five new fit slots. A reused score
  consumes zero. A partial or failed individual retains its recorded
  fit work and failure status without incrementing completed counts.
- A driver may exhaust admissible work before the deadline. Record
  the reason, its actual elapsed time and its last available results.
- A result may reach an evaluator before cutoff and reach the driver
  afterward. Record it as late when observable. If the worker stops
  without confirming its final work, record the work as unknown.
- A test refit or score failure leaves the original selection frozen
  and makes that score unavailable.

## Requirements

### Functional requirements

| ID | Requirement | Acceptance evidence |
| --- | --- | --- |
| FR-001 | Compare irongolem's `distinct-v1` policy with pinned native GOLEM 0.5.0. Freeze the time, software, hardware, graph catalogue, starters, seeds, datasets and folds before measured runs. | Both drivers and all run records match the pinned configurations. Direct FEDOT checks certify fold parity on both datasets. |
| FR-002 | Enforce the same monotonic 60-second wall-clock deadline for each driver. Include initialization, search, evaluation and exchange. At cutoff stop admission and interrupt unfinished work while preserving earlier completions. | A controlled clock, delayed worker and slow startup fixture demonstrate the cutoff. A better late result leaves the frozen winner and on-time counts intact. |
| FR-003 | Record dispatched individuals, completed valid evaluations, distinct graph IDs, reused fitness, failed and incomplete work, and confirmed and unknown fits. | Replay the event records to reproduce totals and the 15-, 30-, 45- and 60-second checkpoints. Exercise duplicates, a partial CV result, and work interrupted at the deadline. |
| FR-004 | Select the earliest submitted graph on an exact tie for best pooled development F1. Select the shared starter by that score and the fixed starter order. | Independently reconstruct each winner and the shared starter from the on-time results and development parity records. |
| FR-005 | Freeze both starters and all terminal outcomes before either holdout is opened. Enforce the refit, feature, prediction and label barriers across both datasets. | The receipt ties choices to all 40 run records and data pins. A tampered input blocks test access. Phase records establish the order. |
| FR-006 | Report paired throughput, search progress and held-out quality against GOLEM and the best starter. | Per-seed records and aggregate contrasts reconcile with independent scores and counts. Report ties, incomplete pairs and uncertainty. |

### Benchmark protocol

#### Workload and timing

Use two fresh real tabular multiclass datasets from distinct domains.
Pin their sources, feature columns, groups where applicable, disjoint
holdouts and five development folds before any benchmark fitting. Check
dependent groups, duplicate feature rows and class coverage. Pair seeds
1–10 on each dataset. Run one pair at a time on the same host and alternate
driver order by seed. Give each run a fresh evaluator and cache. Reuse
the pinned 1,110-graph catalogue, six ordered starters, population of
six, FEDOT snapshot and fit seed 42 from the 300-fit experiment.
[Reference workload and software pins](../005-rust-search-policy/plan.md)

The benchmark clock includes launching and initializing the driver and
evaluator, graph search, the six starter evaluations, later evaluations,
and result transfer and validation. Prepare input files and verify
parity before this clock starts. Stop search admission at cutoff and
interrupt work in flight. Use a common, predeclared shutdown tolerance
for cancellation and resource release. Log shutdown latency and
confirm resource release before the next run. Mark any late admission,
use of a late result or shutdown beyond the tolerance as a deadline
violation. Reporting may read the immutable on-time record after
cutoff. Charge held-out refits and scoring separately.

A completion requires a valid fitness from all five folds available to
the driver at or before the cutoff. Preserve per-individual and per-fold
events for unfinished work. At each checkpoint count only the results
available by that time. Report successful completions, distinct IDs,
distinct OOF vectors, elapsed time and time spent in startup, evolution,
fitting, scoring and result exchange where observable. The previous 300-fit
and nine-step limits belong to the fixed-fit reference. The deadline
governs the timed runs. [AMLB comparison methodology](https://www.jmlr.org/papers/v25/22-0493.html)

#### Selection and scoring

Use the same five fixed development folds and pooled out-of-fold
weighted F1 for both drivers. Fit a fresh pipeline on four folds and
score it on the fifth, then pool all five out-of-fold predictions by
source row ID. Verify starter parity and select the best starter from
the independent development check. Timed searches evaluate their own
starters from scratch within the same wall-clock allowance. Starter
checks cannot provide precomputed fitness to either driver.

For each scheduled run, select the graph with the best pooled F1 among
on-time completions, breaking exact ties by submission order. Freeze
the policy, the inputs, both starters and every winner or terminal
outcome before any test access. Refit each distinct frozen graph on
its full development partition. Require terminal refit records for both
datasets before test features are read. Retain missing refits and scores
against the original choice. Use the predictions of the 60-second selections
for held-out comparisons. Earlier checkpoints use development results.

#### Comparison and reliability

For each dataset, report per-seed counts and their paired differences,
with mean and median total and distinct completion counts. Include all
scheduled terminal runs in the accounting. Preserve zero, timeout and
failure counts. If timing records are invalid or unavailable, mark
affected estimates and show the reason.

Calculate three paired held-out weighted F1 differences on each dataset.
They are Rust minus GOLEM, Rust minus the best starter, and GOLEM minus
the best starter. Use the same held-out rows for all scores. A quality
pair requires valid timed records and available scores for both winners
and the shared starter. Report descriptive ties within `1e-8` and the
number of wins, ties, losses and unavailable pairs. Report mean
differences over eligible pairs.

For a complete cohort of ten pairs on a dataset, use 10,000 paired
bootstrap replicates with seed 104729. Draw paired seeds and use the
same resampled test units for all graphs and contrasts. Resample whole
groups when groups define test units, or rows within class otherwise.
Use two-sided percentile intervals with Bonferroni adjustment for six
comparisons at a nominal 5% family error rate. The per-tail probability
is `0.05 / (2 × 6)`. Identify a supported direction when the full
interval is strictly on that side of zero. A suite-level directional
claim for a contrast requires complete cohorts and agreement on both
datasets. Report overlapping-zero or incomplete comparisons as
unestablished. The benchmark can establish throughput gains with
inconclusive test F1 differences.

### Key entities

- **Evaluation record** carries a submission ID, graph ID, fit work,
  fitness when available, and elapsed completion and failure events.
- **Timed run** binds a driver, seed, pinned workload, cutoff, terminal
  reason and the record of on-time evaluations.
- **Frozen selection** binds the two best starters, all run records
  and the winners or outcomes used for holdout scoring.
- **Paired comparison** joins the drivers by seed and dataset and links
  their throughput, test differences and uncertainty.

## Success criteria

- **SC-001** A controlled timing fixture reproduces the on-time prefix
  exactly, excludes late and incomplete results, and stops new work at
  cutoff for both drivers.
- **SC-002** All 40 scheduled runs have terminal records. Independent
  replay reproduces total and distinct counts, checkpoint scores and
  each winner from the on-time results.
- **SC-003** Phase records show the suite freeze before test access,
  both refits before feature reads, and both prediction files before
  label reads. Independent test F1 agrees within `1e-8`.
- **SC-004** The report states throughput and quality for both drivers,
  reconciles all paired counts and cohort estimates, and follows the
  prescribed decision rule even when neither driver reliably wins.

## Assumptions

- The 60-second primary budget includes startup. The previous
  startup-plus-search sums support this initial choice. Planning pins
  the datasets, machine, shutdown tolerance and deadline verification
  before measured runs.
- Use the existing native GOLEM 0.5.0 revision
  `2ee6d82b9e4846598020e39d5f052bef2669a7e7` and FEDOT revision
  `d1875e7a1ba49c94d13c51d97ec78829bf459ca8`. The comparison applies
  to the pinned policies and the selected CPU workloads.
