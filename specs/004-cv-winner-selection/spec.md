# Feature specification for cross-validation winner selection

- **Working branch** `feat/port-golem-optimiser`
- **Created** 2026-12-08
- **Status** Draft ready for maintainer review and planning

Select pipeline graphs by five-fold cross-validation and measure whether
either driver consistently improves on the best starting graph on fresh
held-out data. The [branching benchmark](../003-fedot-graph-benchmark/spec.md)
supplies the pinned FEDOT revision, GOLEM 0.5.0 revision, starting population,
graph catalogue and search policies. Use the
[GOLEM glossary](../../docs/GOLEM-GLOSSARY.md).

On the two Steel Plates splits the test gains changed sign. On Optical Digits
the validation gains were tiny and the best starter won every comparison
against an evolved graph. Cross-validation uses more development rows to
compare graphs. The search still optimizes that estimate, so held-out scores
determine whether the gains carry through. [Prior runs](../003-fedot-graph-benchmark/progress.md) ·
[Model selection and performance evaluation](https://www.jmlr.org/papers/v11/cawley10a.html)

## User scenarios and testing

### Select winners with matched fitting budgets (P1)

A researcher runs both drivers on the same development rows, with the same
five folds and six starters. Each driver evolves its own population. FEDOT
fits and scores each graph under the pinned settings.

**Independent check.** Run the same starter and fixed branching graph
through both drivers. Compare the row-indexed fold predictions, the pooled
score and the ledger of fits. Inject a fold failure and verify that the
individual has no fitness and its charged slots remain visible.

1. For a graph that scores successfully, every development row has exactly
   one out-of-fold prediction. Its fold model and preprocessing were fit on
   the other four folds. A shared node fits once per fold.
2. Each submission reserves five fit slots. The six starters consume 30
   slots. A normal run completes 60 submissions within nine evolution
   steps and uses 300 fit slots.
3. Both drivers select the best starter by pooled out-of-fold weighted F1,
   breaking exact ties by the original starter order. Each run selects the
   best-scoring individual across its submitted graphs, breaking exact ties
   by the earliest submission.

### Keep the test sets sealed through selection (P1)

A maintainer freezes the source data, partitions, fold assignments and
run schedule before fitting. The search and evaluation processes have
access to development data only.

**Independent check.** Run a complete development-only selection with both
test partitions unavailable. Verify that a missing run or a modified fold
assignment, run record or winner prevents held-out scoring.

1. Freeze the best starter for each dataset and the winner or terminal
   outcome for every scheduled run on both datasets before opening either
   test partition.
2. Refit each distinct frozen graph from scratch on all development rows
   for its dataset, once using the pinned fit seed. Finish both datasets'
   refit attempts before opening the test feature files.
3. Save predictions by source row ID before opening test labels. If a
   refit or prediction fails, keep the failure attached to its frozen graph.
   A test result never changes the frozen selection.

### Decide whether evolution beats the best starter (P1)

The researcher sees both drivers' out-of-fold and test differences to the
same starter, including how often each driver improves, ties or falls behind.

**Independent check.** Use saved predictions to exercise a gain on both
datasets, a gain on only one, a tie and a missing matched run.

1. Show every scheduled seed, its fit accounting, the selected graph and
   the difference from the starter. Report unavailable scores and partial
   runs alongside complete results.
2. Decide whether the gains are reliable across the two fresh datasets
   using the rule fixed before search. A finished benchmark can show a gain,
   a loss or an inconclusive result.

### Edge cases

- Reject a fold assignment before search if it overlaps the holdout, omits
  a development row, splits a declared group or leaves a class absent from
  a fold's fitting or scoring partition.
- A failed fold, missing or duplicate prediction row, or non-finite score
  makes that individual's fitness unavailable. A finite F1 of zero is valid.
  A fit interrupted after it starts remains charged. Record skipped folds
  and prevent replacement submissions from spending their reserved slots.
- A failed starter or inconsistent starter scoring prevents the shared
  starter comparison on that dataset. A failed final refit or test score
  prevents that seed from qualifying for the matched endpoint.
- An unseen graph with exactly the starter's score is a tie. A repeated
  graph under a new individual ID receives fresh fits. Reuse of an
  unchanged individual's existing score consumes no fit slots.

## Requirements

### Functional requirements

| ID | Requirement | Acceptance evidence |
| --- | --- | --- |
| FR-001 | Keep the pinned FEDOT and GOLEM revisions, graph catalogue, six starters and existing driver policies. Use two fresh tabular multiclass datasets from distinct domains for the reliability decision. | Run manifests agree on the reference revisions, settings, graph inputs, resources, dataset fingerprints and schedule. |
| FR-002 | Freeze the holdout and all five development folds per dataset before fitting. Share those exact folds and the pinned fit seed across drivers, candidates and search seeds. Keep declared groups together. | Fold coverage, group membership and disjointness checks pass. Both drivers consume the same fold assignments. |
| FR-003 | Refit the entire graph inside each fold, predict on that fold without scoring labels, and assign fitness only when all five folds succeed. | Live DAG parity on development rows matches direct FEDOT calls. The pooled F1 independently recomputed from one prediction per development row matches the reported score within `1e-8`. |
| FR-004 | Enforce the same fit and evolution limits and report the work both drivers actually perform. | Ledgers show slots, root model-fit invocations, fold outcomes, node fits, reuse, rejected graphs and elapsed phases. Full-budget comparisons require matched work. |
| FR-005 | Use out-of-fold weighted F1 to select each run's winner and the shared best starter. | Recompute both selections from submitted individuals, including exact ties and starter agreement within `1e-8`. |
| FR-006 | Freeze all selections and their input fingerprints before any test access, then refit and score the frozen graphs. | Changed inputs fail verification. Phase records show all refits finished before test features opened and predictions were saved before labels opened. |
| FR-007 | Compare both drivers with the same best starter on each dataset under the prespecified reliability rule. | The report includes per-seed gains, paired intervals, eligible pairs and a conclusion that follows the rule for positive, negative, tied and missing outcomes. |

### Benchmark protocol

#### Data and folds

The implementation plan names two fresh tabular multiclass datasets
whose test outcomes have never been used in this project. Record source
provenance, row and group identifiers, class counts, fixed partitions and
fingerprints before any fit. Use a valid published independent holdout when
available. Otherwise freeze a holdout before creating development folds.
Keep known dependent rows and exact duplicate feature vectors together
through both splits. Reject ambiguous duplicate labels or an infeasible
partition before admitting a dataset. The previously examined Steel
Plates and Optical Digits data serve as regression cases.

Use five fixed development folds with seed 43 where assignment uses
randomness. Stratify by class where feasible while preserving declared
groups. Each fold uses four folds for fitting and one for scoring. Pool all
five sets of out-of-fold predictions by source row ID and calculate one
support-weighted multiclass F1. Retain the fold scores for inspection. The
negative pooled F1 is the fitness returned to each driver.
[Cross-validation and grouped splits](https://scikit-learn.org/1.6/modules/cross_validation.html)

#### Search budget and work accounting

Pair search seeds 1–10 on each dataset. Keep population limit six,
nine evolution steps, fit seed 42, one CPU evaluation worker and one
model thread. Cap each run at 300 fold-fit slots, with five slots per
submitted individual. Reserve all five together before dispatch. Record
one terminal outcome per slot and allow at most one root model-fit
invocation in it. A submission requires five remaining slots. Failed or
skipped slots stay charged. A graph rejected before submission costs no
slots. Final test refits are accounted for separately from search.

Report best pooled F1 and elapsed time at shared checkpoints of 30, 60,
120, 180, 240 and 300 charged slots, when all results in that prefix are
available. Show actual root model-fit invocations alongside those counts.
Compare timing at equal fitting work only where both actual counts match.
The primary endpoint requires 300 charged slots and 300 root model-fit
invocations per driver, a frozen winner with a valid test score on each
side, and a valid shared starter score. Preserve the reason for any
ineligible pair.

#### Held-out reliability decision

For each dataset and driver, average the ten paired-seed differences in
test weighted F1 between the frozen winner and the same frozen starter.
Report the individual differences and win, tie and loss counts with a
`1e-8` tolerance for descriptive ties. Keep test outcomes conditional
on the selected graphs, the dataset and its fixed split.

Use 10,000 paired bootstrap replicates with seed 104729. Within a dataset,
resample paired seed indices together for both drivers and apply the same
resampled test units to every winner and the starter. Resample whole groups
with replacement where groups are the independent units. For row-level
data, resample rows within each class. Recompute weighted F1 from the
resampled predictions before taking the mean difference across seeds.

A driver reliably beats the best starter when all ten pairs are eligible
on both datasets and the one-sided Bonferroni-adjusted lower bound for
its mean test gain is above zero on each. Use the 1.25th percentile for
each lower bound to cover the four prespecified driver-by-dataset
comparisons at a nominal family error rate of 5%. An incomplete schedule
or a lower bound at or below zero leaves the corresponding reliability
claim unestablished. Report the measured effects and the reason for the
conclusion. The claims apply to the two prespecified tasks.

### Key entities

- **Frozen partition and folds** hold source row IDs, group identity where
  available, exact memberships and fingerprints.
- **Individual and fold-fit record** identify the graph, lineage, fold,
  resource use, fit status and row-aligned prediction outcome.
- **Frozen selection** binds the best starter and each validation-selected
  winner or terminal outcome to all run and input fingerprints.
- **Paired comparison** links both runs for a seed to their common starter,
  budgets, held-out differences and eligibility.

## Success criteria

- **SC-001** A direct FEDOT check reproduces the pooled out-of-fold score and
  row order for fixed linear and branching graphs. A fold failure yields
  unavailable fitness and leaves the five slots accounted for.
- **SC-002** A controlled check reaches the full budget of 300 slots and
  300 actual root fits per driver within nine evolution steps. The
  benchmark retains all 40 scheduled terminal records and applies the
  same limits and eligibility checks to each pair.
- **SC-003** The original holdouts remain inaccessible until the selections
  have been frozen. The audit verifies the order of refits, feature access,
  prediction persistence and label access, and independently reproduces
  every available test F1 within `1e-8`.
- **SC-004** A report generated from the saved evidence states whether each
  driver reliably beat the best starter under the prespecified rule.
  The report handles both completed and inconclusive outcomes.

## Assumptions

- The matched budget applies between Rust and GOLEM within this protocol.
  Keeping 60 graph submissions makes five-fold selection a 300-slot
  search, up from 60 fits in the earlier single-split runs.
- The implementation plan pins the datasets and their exact partitions,
  fold assignments and compute setup before any model fits. The primary
  result uses the two preregistered datasets.
- This experiment estimates gains over the best starter under the
  cross-validation protocol. A matched-fit experiment against single-split
  winner selection would require a separately specified comparison.
