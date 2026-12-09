# Feature specification for the deeper and branching FEDOT benchmark

- **Working branch** `feat/port-golem-optimiser`
- **Created** 2026-12-07
- **Status** Implemented and benchmarked

Determine whether graph evolution improves on a strong, fixed starting
population. Rust and Python GOLEM run paired searches, and the same pinned
FEDOT evaluator verifies, fits and scores their pipelines. This benchmark
extends the [classification pilot](../002-fedot-classification-pilot/spec.md)
and uses the [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md).

## User scenarios and testing

### User story 1 — Run matched searches over deeper and branching pipelines (P1)

A researcher runs both search drivers with the same development rows,
starting population, graph rules and budget.

1. Given the six starting graphs and the paired seeds, both drivers attempt
   each starter before evolution and record equivalent validation fitness.
   Every submitted offspring has an individual ID, its graph and its
   available lineage.
2. Across the scheduled runs, each driver produces and successfully scores a
   deeper linear graph and a branching graph that were absent from the
   starting population. The run record identifies the parent and edit that
   produced each one.
3. Given a fixed shared-ancestor graph and a branch whose rows arrive in a
   different order, FEDOT receives the same correctly aligned features and
   produces the same predictions by row ID. The shared node fits once per fit
   of that pipeline.

### User story 2 — Seal the fresh test set (P1)

A maintainer freezes the source, split, workloads and run schedule before any
model fitting. The search drivers can use the development partition while
the test partition is absent from their evaluation environment.

1. A normal search completes with the test file unavailable. The fixed split
   and input audit show that only training rows were used for search fitting,
   and only validation rows were scored during search.
2. Every scheduled run persists its validation-selected winner or a terminal
   outcome. The scorer refits the frozen graphs on train plus validation.
   The test partition stays sealed until selection is frozen and refitting
   is complete. Scoring uses held-out features for prediction and reads
   held-out labels afterward to calculate test F1.
3. A changed graph, run schedule or split fingerprint prevents test scoring
   against that selection record. The original selection record and any
   diagnostic failure remain available.

### User story 3 — Compare evolution with the starting pipelines (P1)

A researcher can tell whether either search finds a stronger graph and
whether its validation gain carries through to the held-out rows.

1. For each driver and seed, the report identifies the best starter, the
   selected winner, and the best validation F1 at each evaluation checkpoint.
   The report distinguishes a new graph with better validation fitness from
   a tie or a starting graph that retains the best score.
2. The report gives the paired test F1 difference between the winner and the
   frozen starter on the same row IDs. It includes positive, tied, negative,
   and unavailable comparisons and preserves all recorded failures.
3. The paired comparison shows how much work each driver performed, which
   evaluation checkpoints they both reached, and the time and validation
   quality at those checkpoints. It lists each driver's selection and
   inheritance policies alongside the measurements.

## Benchmark protocol

### Pinned data and scoring

| Item | Setting |
| --- | --- |
| FEDOT | `aimclub/FEDOT`, refactor snapshot `d1875e7a1ba49c94d13c51d97ec78829bf459ca8`. [Pinned source][fedot] |
| GOLEM | `aimclub/GOLEM` 0.5.0 at `2ee6d82b9e4846598020e39d5f052bef2669a7e7`. [Pinned source][golem] |
| Dataset | UCI Steel Plates Faults. The verified source has 1,941 rows, 27 numeric features and seven fault classes. Use the 27 feature columns as inputs and derive a single class ID from the seven one-hot target columns in source order. [UCI dataset][dataset] |
| Source fingerprint | SHA-256 of `Faults.NNA` is `08994f5b0185a8e6cc22afe9910fd36834990fb1ca30852ed79012a832fbff55`. The source was checked for finite features, one active target per row, and duplicate feature rows. The check found zero exact feature duplicates. |
| Frozen split | Use original zero-based row IDs. In scikit-learn 1.6.1, stratify by class and hold out 20% with seed 42. Stratify the remaining rows again and hold out 25% of them for validation with seed 43. The verified counts are 1,164 train, 388 validation and 389 test. All classes occur in all three partitions. Persist the exact assignments, input fingerprint and class counts before the first model fit. |
| Split fingerprint | Use SHA-256 of the UTF-8 compact JSON object with sorted keys `test`, `train` and `validation`, sorted source row IDs in each list, and no whitespace or trailing newline. The verified digest is `3a2b074a48033af17a56167f8aaf1f9dcab4ab53536ae4d3a8d3a058d53ba8fc`. |
| Fitness | FEDOT's support-weighted multiclass F1. The fitness returned to either search is the negative of validation F1. Report F1 on its original scale, with larger values preferred. Use the same fit seed 42 and pinned operation defaults across searches. [FEDOT metric][metric] |

Freeze the development and test partitions separately. All preprocessing
learns from the fitting rows for that phase. Every search score uses the
same validation split. The holdout scorer refits each distinct selected graph
and the best starter from scratch on the combined 1,552 development rows.
It reports one prediction for every test row and links each run to the
score for its frozen graph.

### Graph rules and starting population

- A pipeline has one classifier root, `logit` or `knn`. Its preprocessors
  are `scaling`, `normalization`, and `poly_features`. Allow at most one
  `poly_features` node per graph, after a `scaling` or `normalization`
  node. This adds a nonlinear transformation to the search space. Every
  node reaches the root. Length is 2–6 nodes and depth is at most 5 nodes.
  [FEDOT polynomial features][poly]
- Each preprocessor has zero or one parent. The root has one or two parents.
  Two root parents must have different operation names, as required by the
  pinned FEDOT verifier for these operations. The two paths may share an
  ancestor. The adapter preserves shared nodes. [FEDOT rules][rules] ·
  [FEDOT adapter][adapter]
- Use the pinned defaults for every operation. Graph identity includes
  operation names, parameters, directed edges and shared nodes. It is
  independent of incidental node order and generated UIDs. Keep the
  `poly_features` column sampling reproducible through the shared fit seed.
- These bounds give 1,110 distinct graphs at the pinned defaults by
  structural enumeration. There are 128 linear graphs, 290 graphs with
  separate branches and 692 graphs with a shared ancestor.
  A two-parent graph merges both parents' feature outputs in a deterministic
  order. The outputs must represent the same unique row IDs in the same row
  order before merging. Missing or duplicate rows fail the evaluation.
  [FEDOT merge behavior][merge]
- Both drivers can replace an operation within its role and make structural
  edits that add or remove preprocessing nodes or change branching. Freeze
  and record the enabled edits and settings before search.

| Order | Starting graph |
| ---: | --- |
| 1 | `scaling → logit` |
| 2 | `scaling → knn` |
| 3 | `normalization → logit` |
| 4 | `normalization → knn` |
| 5 | `scaling → poly_features → logit` |
| 6 | `scaling → knn ← normalization` |

### Matched budget and decision rules

- Pair search seeds **1–10**. Each run has one CPU evaluation worker, one
  model thread, a population limit of six, **60 submitted pipeline
  evaluations including the six starters**, and at most **nine evolution
  steps**. Both drivers have the same limits and graph rules.
- A submitted graph consumes one attempt when it scores successfully or
  fails. Reusing an unchanged individual's score or rejecting a graph
  before submission consumes no attempt. Each individual ID is submitted
  at most once. A newly submitted individual with
  a previously seen graph receives a fresh evaluation. Record submitted
  successes, failures, rejections, reuse and actual node fits separately.
- Compare drivers at shared checkpoints of **6, 12, 24, 36, 48 and 60**
  attempts. Include a seed in the 60-attempt comparison only when both
  drivers reach it. At each checkpoint, use the validation results from the
  first N submissions by attempt ID and the elapsed time until those results
  were available. Report shorter runs and their stop reasons.
- Choose the **best starter** using the highest validation F1 among the six
  starters, breaking exact ties by the table order. The drivers and seeds
  must agree on starter scores within `1e-8` and select the same best
  starter. Choose each search's **winner** by the highest observed
  validation F1 among all successful submissions, with an exact tie going
  to the earliest submission.
- Freeze the starter and every run outcome before opening the test
  partition. Score only the starter and graphs selected as winners. Test
  scores never enter the fitness or alter the frozen choices.
- Report validation and test differences as **winner F1 minus best-starter
  F1** for each run. Count a strict validation win when an offspring graph
  differs from every starter and the difference exceeds `1e-8`. Treat
  absolute differences of at most `1e-8` as ties. Report the test difference
  even if validation improves and test quality falls.
- On the paired 60-attempt seeds with both test scores, report each driver's
  mean test difference and a 95% paired bootstrap interval from 2,000
  class-stratified test-row resamples
  with fixed seed 104729. Each replicate uses the same resampled rows for
  the starter, both drivers and every scored seed. Report the number of
  distinct winning graphs and the number of completed seed pairs. An
  interval spanning zero leaves the direction of the mean gain unresolved.

### Edge cases

- Invalid graph shapes, row mismatches, missing or duplicate replies, and
  non-finite fitness have explicit outcomes. Known valid zero F1 is a score.
  Interrupted evaluations count each outstanding submission once and stop
  search, preserving earlier outcomes.
- If a starter fails or starter scores disagree beyond the stated
  tolerance, the report identifies the affected runs and blocks the shared
  starter comparison. A terminal run without a winner has no test score.
- A valid search can finish with the starter still winning. Its result,
  including a zero test difference for the same graph, remains in the
  report. A failed refit or test score remains separate from search fitness.

## Requirements

| ID | Requirement | Acceptance evidence |
| --- | --- | --- |
| FR-001 | Both drivers MUST use the pinned software, frozen development rows, common starting population, graph rules, fit settings and resource limits. | Paired manifests match the pins, fingerprints, settings and six starters. |
| FR-002 | Rust and GOLEM MUST each drive their own evolution, with FEDOT performing domain verification, fitting and scoring for both. | Each driver records an evaluated deeper linear offspring and branching offspring outside the starting population, with lineage. |
| FR-003 | FEDOT evaluation MUST preserve graph structure, shared ancestors and row identity across branches. It MUST fit only on the designated fit rows and predict without scoring labels. | Fixed chain, polynomial, branch and shared-ancestor cases agree with direct calls to the pinned FEDOT operations within `1e-8` F1 and produce identical row-indexed labels. Shuffled parent rows preserve outcomes. A missing or duplicate parent row fails. |
| FR-004 | Both drivers MUST enforce the same attempt and step limits and record each submitted outcome. A report that compares search quality or time at a budget MUST use a checkpoint both drivers reached. | Reconcile `attempted = successful + failed`. Check first and last matched points and preserve failed and shorter runs. |
| FR-005 | The test partition MUST remain sealed until the split, best starter and every run's selection record are frozen. Only the scoring phase may use test data, for the refitted frozen graphs. | Search with test files absent, a changed selection record rejected, and chronological evidence of selection, final fit, test prediction and scoring. |
| FR-006 | The report MUST show whether each driver improves on the best starter on validation and whether that gain carries through to held-out test F1. | Per-seed winners and paired differences, win/tie/loss counts, interval and reportable outcomes when gains are zero or negative. |
| FR-007 | The report MUST preserve individual histories, actual work counts, elapsed search time and stage timings for evolution, evaluator exchange, FEDOT fitting and scoring. | Time and validation F1 at common attempts, counts of node fits and distinct graphs, and separate final refit and test timings. |

### Key entities

- **Pipeline graph and individual** — the operation graph and its run-local
  evaluation and lineage record.
- **Frozen split** — the pinned data fingerprint, row assignments and
  class mapping used by all runs.
- **Frozen selection record** — the best starter and each scheduled run's
  validation-selected graph or terminal outcome, with their provenance.
- **Paired comparison** — the two run records for a seed and their
  evaluation-budget checkpoints, work counts and starting-pipeline gains.

## Success criteria

- **SC-001** Both drivers successfully score new deeper linear and branching
  graphs. The shared-ancestor and shuffled-row checks pass.
- **SC-002** All 10 scheduled pairs have terminal records. At least one pair
  completes 60 evaluations on each side inside nine evolution steps and has
  both final test scores. The report checks accounting and both limits for
  every run.
- **SC-003** Selection records are frozen before the test partition opens.
  Each successful final score has 389 row-aligned labels and agrees with an
  independent weighted F1 calculation within `1e-8`.
- **SC-004** The comparison answers whether either search beats the best
  starter on validation and on the shared holdout, with paired differences,
  uncertainty and auditable fit counts. A plateau is a complete result.

## Assumptions and pinned evidence

- All 1,110 graphs passed the pinned classification verifier without fitting.
  A pipeline whose classifier had two parents with the same preprocessing
  operation failed validation.
- The previous pilot verified fitting and scoring for `scaling`,
  `normalization`, `logit` and `knn` on two-node graphs through FEDOT's
  registered operations. That path accommodates the legacy preprocessors
  that fail through the pinned TensorData pipeline path. The polynomial
  operation is registered at this pin. This benchmark requires fitting and
  scoring parity for the additional operation and full DAG execution before
  the measured search. [FEDOT polynomial features][poly]
  [Pilot evidence](../002-fedot-classification-pilot/research.md)
- The pinned merger filters each parent's rows by membership and concatenates
  feature blocks. The required same-order check addresses the case where
  parents have identical row sets in different orders. [Pinned merger][merge]
- The dataset supports a comparison on held-out fault rows. The source schema
  provides no plate identifier for a split grouped by plate.
  [UCI dataset description][dataset]

[fedot]: https://github.com/aimclub/FEDOT/tree/d1875e7a1ba49c94d13c51d97ec78829bf459ca8
[golem]: https://github.com/aimclub/GOLEM/tree/2ee6d82b9e4846598020e39d5f052bef2669a7e7
[dataset]: https://archive.ics.uci.edu/dataset/198/steel+plates+faults
[metric]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/composer/metrics.py#L223
[poly]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/operations/evaluation/operation_implementations/data_operations/sklearn_transformations.py#L197
[rules]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/pipelines/verification_rules.py#L39
[adapter]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/pipelines/adapters.py#L12
[merge]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/data/merge/data_merger.py#L111
