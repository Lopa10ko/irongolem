# Feature specification for a Rust search policy that explores more distinct graphs

- **Working branch** `feat/port-golem-optimiser`
- **Created** 2026-12-08
- **Status** Draft ready for maintainer review and planning

Spend the Rust search's existing 300-fit budget on distinct pipeline graphs.
Measure its held-out test F1 against the winner from pinned native GOLEM and
against the best starting graph. Use the same graph rules, fitting protocol
and resources for the two drivers. [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md) ·
[Cross-validation benchmark](../004-cv-winner-selection/spec.md)

The previous Rust runs submitted an average of 28.5 distinct graphs out of
60 on HAR and 32.6 on student outcomes. Across both datasets, 589 repeated
submissions consumed 2,945 of Rust's 6,000 root fits. Within each run, the
repeated graph IDs produced identical fold predictions and pooled fitness.
Spending those fits on new legal offspring gives the search more graphs to
choose from. Fresh test scores will show whether the broader search improves
the selected graphs. [Prior run records](../../benchmarks/results/fedot-cv-benchmark/) ·
[Prior results](../004-cv-winner-selection/progress.md)

## User scenarios and testing

### Spend the cap on distinct graph evaluations (P1)

A developer uses the Rust optimizer to explore more of the branching
catalogue at the same model-fit budget. Rust still chooses the parents,
offspring and survivors, and FEDOT still fits and scores each submitted
graph.

**Independent check.** Run the policy with a fixed, finite fitness fixture
that produces duplicate proposals, exhausts the active parents' legal
edits, and permits a full 60-submission run.

1. Equivalent graph representations with the same canonical ID consume at
   most one submission per run, including proposals in the same batch.
   A failed submission still counts and keeps its ID occupied.
2. An active scored parent with an admissible, unseen mutation can contribute
   offspring. When the active population has no such edit, the search uses
   earlier scored parents with legal unseen edits. Each submission records
   the parent individual and mutation.
3. The full-budget fixture supplies enough legal offspring within nine
   steps for Rust to dispatch 60 distinct graphs, including the six
   starters. If no eligible edit remains after considering the earlier
   parents, the run stops with an explicit reason and preserves its fit
   history.

### Compare on fresh test sets at matched work (P1)

A researcher selects winners using the same fixed development folds for
Rust and GOLEM. The test scorer receives the frozen choices after both
datasets' scheduled searches have reached terminal outcomes.

**Independent check.** Keep both test partitions unavailable during a paired
search. Verify that changing a fold assignment, the Rust policy version,
a terminal result or a selected graph blocks scoring against the receipt.

1. Both drivers complete the same cross-validation protocol under the
   300-fit cap. The six starters are evaluated first and use 30 slots.
   Every submitted individual consumes five slots. Repeated graph IDs
   submitted by native GOLEM consume the same five slots.
2. Choose the shared best starter and each run's winner by pooled
   out-of-fold weighted F1. Freeze the exact policy, inputs and all 40
   terminal run records before either test partition is opened.
3. Refit each distinct frozen graph on its full development partition.
   Complete refits on both datasets before opening either test feature
   file. Persist both sets of row-aligned predictions before opening
   either label file.

### Decide whether Rust beats both references (P1)

The researcher sees the paired test F1 difference from GOLEM's winner and
from the best starter for every seed, along with matched-work timing and
search coverage.

**Independent check.** Use saved predictions to exercise a positive result
against both references on both datasets, a gain against only one reference,
a zero lower bound, a regression and a missing eligible pair.

1. Count wins, ties, losses and unavailable results for each contrast on each
   dataset. Include distinct submitted graphs, fit counts, errors and
   elapsed time.
2. Declare reliable superiority only when all four adjusted lower bounds
   are strictly positive and the full paired cohorts are available.
   Report available effects and bounds, with the reason for any missing
   estimate.

### Edge cases

- A graph can have several mutation paths. Use its canonical ID from the
  catalogue for submission eligibility. Distinct canonical IDs remain
  distinct even when their fitness or predictions coincide.
- Track dispatched canonical graph IDs throughout the run. Rejected
  duplicates consume no fit slots. Reusing an unchanged individual's
  existing score consumes no slots. Failed or skipped folds keep their
  reservations and unknown root work remains visible.
- A batch can end short when eligible mutations run out. Continue from
  other eligible scored parents while the generation and fit limits allow,
  and preserve the terminal outcome when the available mutations are
  exhausted.
- If starter scores disagree beyond `1e-8`, a starter fails, or a required
  test score is unavailable, retain the evidence and mark the affected
  comparisons ineligible. A finite score of zero is valid.

## Requirements

### Functional requirements

| ID | Requirement | Acceptance evidence |
| --- | --- | --- |
| FR-001 | Rust owns the policy and makes at most one dispatch per canonical graph ID within a run. | Replay the same fitness fixture and seed to reproduce graph order, lineage and fit accounting. Verify duplicates against starters, the current batch, previous batches and failed evaluations. |
| FR-002 | Rust generates offspring with the existing graph rules and can continue through earlier scored parents when the active population is exhausted. | Every submitted change is a legal edit of its recorded parent. The full fixture reaches 60 distinct submissions. The exhausted fixture stops cleanly with the actual smaller budget. |
| FR-003 | Keep native GOLEM as the reference and match the graph space, starter order, fit settings and actual model-fit budget on eligible pairs. | Run manifests agree on the catalogue, folds and resource caps. Both paths show 300 charged slots, 300 actual root invocations and at most nine evolution steps on full pairs. |
| FR-004 | Select the best starter and each run's winner using the same pooled out-of-fold weighted F1. Bind the results to two fresh, prespecified datasets and their frozen folds. | Live fold parity and independent scoring pass. Recompute the starter and each earliest best winner from the run records. |
| FR-005 | Freeze all choices and complete both datasets' refits before either test feature read. Save both prediction sets before either test label read. | Reject a modified input or choice before test access. Audit global freeze, refit completion, feature access, prediction persistence and label access using matching fingerprints. |
| FR-006 | Report Rust's paired test F1 differences to GOLEM and to the starter under a predeclared rule. | The report includes all scheduled pairs, exact eligibility, four adjusted bounds and the resulting decision. Fixtures cover ties, regressions, missing results and gains limited to one contrast or dataset. |
| FR-007 | Report search coverage and cost at shared checkpoints. | Show distinct graph IDs, excluded proposals, reuse, charged and actual fits, quality and elapsed phases. Report timing comparisons only at equal confirmed root-fit counts. |

### Benchmark protocol

#### Search policy and fit accounting

Use the existing canonical graph identity, six ordered starters, a
population limit of six and the catalogue of 1,110 graphs. Keep Rust's
fitness-based inheritance. Parent selection considers scored individuals
with eligible edits. Apply the existing mutation families to unseen legal destinations.
Use earlier scored individuals when the active population has no eligible
edit, and retain every such parent's lineage in the run history. The data
structures and proposal ordering for the seeded run belong in the plan.

Pair seeds 1–10 on each dataset. Cap each run at 60 submissions, including
the six starters, and nine evolution steps. Reserve five slots together
before dispatching each individual and allow at most one root fit per slot.
Both drivers use one CPU evaluator worker, one model thread and fit seed
42. Every eligible pair has 300 charged slots and 300 confirmed root fits
per driver, with unknown work excluded from the confirmed count. Report checkpoint results at
30, 60, 120, 180, 240 and 300 charged slots once all outcomes in the
corresponding prefix are known. Show actual work alongside them. Record
final refits separately from search.

#### Selection and the test seal

Before measured fitting, pin one Rust policy version and its settings, both
dataset sources, the test partitions, the five development folds per
dataset and the run schedule. Use two fresh tabular multiclass datasets from
distinct domains whose test scores have not informed development. Reuse
the group, class and duplicate-row checks from the CV benchmark. Previously
evaluated datasets and fixed fitness fixtures serve as development evidence.
Cross-validation scores drive selection and the fresh holdouts evaluate the
choices. [Model selection and performance evaluation](https://www.jmlr.org/beta/papers/v11/cawley10a.html)

Use the existing five-fold FEDOT evaluator and pooled weighted F1. First
verify direct FEDOT parity and fold row alignment on each new development
partition. Check agreement on the six starter scores across both drivers
and all seeds. Break exact starter ties by the fixed starter order and
winner ties by earliest submission. Freeze both datasets' starter choices or
unavailable outcomes, all 40 winner or terminal outcomes, graph and policy
fingerprints and raw run digests before any test access. Preserve failed
refits and unavailable scores against the original choices. A holdout
whose results informed later policy changes becomes development evidence
for those changes.

#### Reliability decision

For each dataset and paired seed, define these two test F1 differences.

| Contrast | Difference |
| --- | --- |
| Against GOLEM | Rust winner F1 minus the GOLEM winner F1 for the same seed |
| Against the best starter | Rust winner F1 minus the shared frozen starter F1 |

Evaluate both contrasts on the same held-out rows. A pair is eligible when
both drivers reach the full confirmed fit budget and both winners and the
starter have valid test scores. Use `1e-8` as the descriptive tie tolerance.

For each dataset, compute the mean difference across the ten paired seeds.
Use 10,000 paired bootstrap replicates with seed 104729. In each replicate,
resample paired seed indices and use one common test sample for all scored
graphs and both contrasts. Sample with replacement. Resample whole groups
where groups define independent test units. Otherwise resample test rows
within each class.
Recompute weighted F1 on each sample before forming paired differences.

Use the 1.25th percentile as the one-sided adjusted lower bound for each of
the four prespecified comparisons, with a nominal Bonferroni family error
rate of 5%. A reliable Rust win requires all ten eligible pairs on each
dataset and all four bounds above zero. Report an unestablished claim when
a bound is zero or lower or a cohort is incomplete. Report the two contrasts
separately as well as the joint verdict. This decision covers the two
prespecified datasets and their frozen test partitions.

### Key entities

- **Graph and individual** carry canonical identity, submission and lineage.
- **Fit record** accounts for each reserved fold, root invocation and outcome.
- **Frozen selection** binds the policy, both shared starters, winners or
  terminal outcomes, and the inputs used to select them.
- **Paired comparison** links both search runs and the common starter to
  fit eligibility, test differences and the reliability decision.

## Success criteria

- **SC-001** A deterministic fixture reaches 60 distinct Rust submissions
  and exactly 300 confirmed root fits within nine steps. Duplicate and
  exhausted-parent cases terminate with correct lineage and fit accounting.
- **SC-002** All 40 scheduled runs have terminal records. Both drivers
  reproduce the fixed development-fold parity checks and meet the same
  cap. Reports reconcile actual work and make missing or shorter pairs
  visible.
- **SC-003** Test access follows the suite freeze and refit completion.
  Predictions precede test-label access. Independent weighted F1 matches
  each available test score within `1e-8`.
- **SC-004** The comparison gives per-seed gains, search coverage and
  fit-matched timings. The reliability decision matches the fixed rule
  when Rust wins, ties, regresses, or lacks enough evidence.

## Assumptions

- The [branching benchmark](../003-fedot-graph-benchmark/spec.md) and the
  [CV benchmark](../004-cv-winner-selection/plan.md) supply the reference
  pins, FEDOT verification and graph catalogue. Use the existing native
  GOLEM 0.5.0 baseline policy.
- The implementation plan pins the two fresh datasets and the exact folding
  protocol before fitting. The paired endpoint tests the revised Rust policy
  against GOLEM and the shared best starter.
