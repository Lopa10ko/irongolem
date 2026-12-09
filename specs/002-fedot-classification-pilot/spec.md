# Feature Specification: FEDOT classification pilot

**Working branch** `feat/port-golem-optimiser`  
**Created** 2026-12-07  
**Status** Draft for review.

Run one real tabular classification search with Rust driving evolution and
Python FEDOT fitting and scoring each pipeline. This pilot follows the
[standalone Rust search](../001-core-graph-search/spec.md) and uses the
[GOLEM glossary](../../docs/GOLEM-GLOSSARY.md).

## Pinned reference and workload

| Item | Pilot setting |
| --- | --- |
| FEDOT | `aimclub/FEDOT`, branch `refactor/fedot_1.0.0`, commit [`d1875e7a1ba49c94d13c51d97ec78829bf459ca8`][fedot]. GitHub showed this as the branch tip on 2026-12-07. The snapshot declares FEDOT package version `0.7.5` and requires GOLEM `>=0.5.0,<0.6.0`. [Package manifest][versions] |
| Python search reference | GOLEM 0.5.0, commit [`2ee6d82b9e4846598020e39d5f052bef2669a7e7`][golem], driving the same pinned FEDOT fitter and scorer. |
| Dataset | Wine recognition via [scikit-learn `load_wine`][wine] from version 1.6.1. It has 178 rows, 13 numeric features and three classes. |
| Split | With original dataset row IDs, select 20% for test using stratification and seed 42. Split 25% of the remaining rows into validation using stratification and seed 43. The verified counts are 106 train, 36 validation and 36 test. Every split contains all three classes. Save the exact row assignments for both searches. |
| Pipeline graph | One preprocessing node (`scaling` or `normalization`) feeds one classifier root (`logit` or `knn`). Start both searches with `scaling → logit` and `normalization → knn`. The two other combinations are available to evolution. Record the shared operation parameters before the runs. [Preprocessors][preprocessors] · [Classifiers][classifiers] |
| Objective | Maximize FEDOT's validation support-weighted F1. The fitness delivered to Rust is the negative of that F1, so smaller fitness is better. Report positive F1 in the run summary. [FEDOT metric][metric] |
| Run limits | One CPU evaluation worker, at most 12 submitted evaluations and 5 evolutionary steps per run, with search seeds 1, 2 and 3. Use identical fitting seeds, model settings and thread limits on both sides. Score reuse for an unchanged individual consumes no new evaluation. Disable caches shared across individuals for fitted state and evaluation results. |

This pilot measures one small CPU workload. The adapter and transport choices
belong in the implementation plan.

## User Scenarios & Testing

### User Story 1 - Search and fit one classification pipeline (P1)

A researcher starts the Wine search with the two initial graphs. Rust selects
parents, creates and ranks offspring, applies the budget, and returns the
best valid individual. FEDOT checks the domain graph, fits each submitted
pipeline and computes its validation metric.

1. **Given** the pinned environment and seed 1, **when** the researcher runs
   the pilot, **then** the history contains at least one valid graph absent
   from the initial population, shows its parent, and records a score
   produced by fitting it in FEDOT.
2. **Given** the selected graph, **when** FEDOT fits it from scratch on train
   plus validation and predicts the held-out test rows, **then** the run
   records test F1 and a prediction for every test row. The best validation
   fitness wins. On an exact tie, select the earliest submitted individual.

### User Story 2 - Verify graph conversion and evaluation outcomes (P2)

A developer can check the graph representation and the FEDOT results with a
fixed batch before running evolution.

1. **Given** the four permitted pipeline combinations, including a fixed
   case with an explicit supported non-default operation parameter,
   **when** a developer evaluates them through the pilot boundary and by
   calling FEDOT directly, **then** the operation names, supplied parameters
   and parent-to-child edges match. The predicted validation labels match
   by row ID and each weighted F1 agrees within `1e-8`.
2. **Given** a batch with a valid pipeline, a pipeline with a preprocessor
   at its root and a forced fitting or scoring error, **when** FEDOT replies,
   **then** the valid score and each failure are associated with the
   submitted individual ID. FEDOT validation rejects the invalid position
   before fitting. Reordering the results preserves the outcome per ID.

### User Story 3 - Reproduce and interpret the comparison (P3)

A maintainer can rerun the same workload with Rust driving evolution and
with Python GOLEM driving evolution, using the same FEDOT evaluator.

1. **Given** the preset splits, operation catalogue, search seeds and
   resource limits, **when** the maintainer runs both paths, **then** the
   report contains each run's evaluation counts, best validation F1,
   test F1 for its selected pipeline, and timings for the search, request
   exchange, FEDOT fitting and FEDOT scoring.
2. **Given** a repeated seed 1 run on the same host and pinned environment,
   **when** the maintainer compares its normalized report, **then** the Rust
   graph sequence, fitness values within `1e-8`, evaluation counts, and
   winning graph agree. The normalization excludes timings and generated
   node UIDs.

### Edge Cases

- Rust rejects malformed graph data before submission. A submitted individual
  rejected by FEDOT consumes one evaluation attempt and records a validation
  failure without a fit.
- A fit error, scoring error or non-finite score produces a failed evaluation.
  A measured F1 of zero remains a valid result. No evaluation is retried in
  this pilot.
- Missing or duplicate replies fail the affected individual. Unknown IDs
  are reported and discarded. A batch that times out or loses its evaluator
  records outstanding failures and stops with an explicit interruption reason.
- When no individual scores successfully, the run returns its history and
  stopping reason with no winning pipeline. A failed final refit or test
  score is recorded separately from search fitness.

## Requirements

### Functional Requirements

| ID | Requirement | Acceptance evidence |
| --- | --- | --- |
| FR-001 | The run MUST verify that Python imports FEDOT and GOLEM from the pinned source revisions. It MUST record the Rust revision and build profile, host, Python dependencies, dataset fingerprint, exact split row IDs, configuration and seeds. Both search paths MUST use the same split assignments. | Story 3.1 and the run manifest |
| FR-002 | Rust MUST own initial population intake, parent selection, mutation, population ranking, the best individual and the stopping decision. FEDOT MUST receive the requested pipeline graph and perform domain verification, fitting and scoring. | Stories 1.1 and 2.2, with a Rust history entry and a Python fit record for the same offspring |
| FR-003 | The graph crossing the evaluator boundary MUST preserve operation names, explicitly supplied supported parameters and edge direction. The evaluator MUST match replies to individual IDs and return a finite fitness or a failure reason without exposing fitted state to Rust. | Stories 2.1 and 2.2 and the malformed-reply checks |
| FR-004 | Search fits MUST start with an unfitted pipeline and use training rows. Search scores MUST use validation rows. The held-out test rows MUST be used only for final prediction and scoring after selection. | Stories 1.2 and 2.1 and a record of the rows used at each stage |
| FR-005 | Both searches MUST enforce the same attempt and step limits and count each submission once. The history MUST separate pre-submission rejections and reused scores from submitted successes and failures. It MUST include the stopping reason and outcomes for interrupted or unsuccessful runs. | Zero-attempt, final short batch, missing reply and all-failed checks |
| FR-006 | After search, FEDOT MUST reconstruct the selected graph, refit on train plus validation, and report test predictions and weighted F1 without updating search fitness. | Story 1.2 and an independently rescored test output |
| FR-007 | The comparison MUST retain per-seed results on the same host and report search wall time, evolution, request exchange, FEDOT fit, FEDOT scoring and final refit separately. It MUST report best validation F1 against attempted evaluations and elapsed search time. It MUST identify differences in actual fit counts or search policy before interpreting timing ratios. | Story 3.1, per-run counters and a timing breakdown |
| FR-008 | With fixed inputs and seeds, the Rust search and FEDOT evaluator MUST reproduce the normalized graph and fitness history within the stated tolerance. | Story 3.2 and the saved repeat run |

### Key Entities

- **Pipeline graph** — the domain graph identified by operation names,
  parameter values and parent-to-child edges.
- **Individual** — a graph associated with a run-local ID, lineage and
  evaluation outcome.
- **Evaluation result** — the individual ID with a validation fitness or
  a failure reason, and the timing of the submitted work.
- **Run record** — the pinned manifest, generations, submitted evaluations,
  winner, validation scores, test predictions, test score and timings.

## Success Criteria

### Measurable Outcomes

- **SC-001** Seed 1 evaluates at least one valid Rust-generated offspring
  outside the initial population and returns a winner no worse on
  validation fitness than the best scored starting individual.
- **SC-002** All four fixed graphs round-trip and agree with direct FEDOT
  evaluation within `1e-8` weighted F1. The winning pipeline produces 36 test
  predictions and a finite independently verified test score.
- **SC-003** Every run accounts for all submissions with
  `attempted = successful + failed`. No run exceeds 12 attempts or
  5 evolutionary steps. Rejected graphs and reused scores are visible.
- **SC-004** The two search paths report all three seeds, including any
  unsuccessful outcomes. The repeated Rust seed 1 run satisfies Story 3.2.
  The report gives validation quality under the evaluation cap and stage
  timings under the same resource settings.

## Assumptions

- The pinned FEDOT code already supplies pipeline adaptation, classification
  verification, fitting and evaluation. The planning stage will choose which
  existing evaluator entry points expose explicit failures and the required
  timing. [Adapter][adapter] · [Rules][rules] · [Evaluator][evaluator]
- An unchanged individual can retain its score within one run. A new
  individual with a previously seen graph receives a fresh evaluation if
  submitted, using the same fitted-state and result-cache settings.
- The Rust and GOLEM searches may differ in selection, inheritance and
  the amount of work performed. The fixed batch checks the evaluator
  directly. The live comparison measures the configured search paths
  and sets a baseline for later AutoML workloads.

[fedot]: https://github.com/aimclub/FEDOT/commit/d1875e7a1ba49c94d13c51d97ec78829bf459ca8
[versions]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/pyproject.toml#L5
[golem]: https://github.com/aimclub/GOLEM/tree/2ee6d82b9e4846598020e39d5f052bef2669a7e7
[wine]: https://scikit-learn.org/1.6/modules/generated/sklearn.datasets.load_wine.html
[preprocessors]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/repository/data/data_operation_repository.json#L302
[classifiers]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/repository/data/model_repository.json#L375
[metric]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/composer/metrics.py#L223
[adapter]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/pipelines/adapters.py#L12
[rules]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/pipelines/verification.py#L63
[evaluator]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/optimisers/objective/data_objective_eval.py#L33
