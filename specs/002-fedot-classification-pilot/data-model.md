# Pilot data and run record

| Record | Fields and invariants |
| --- | --- |
| Pipeline graph | Node list with operation `name` and object `params`, and `edges` as pairs of zero-based node indices in parent-to-child order. The search accepts one edge from a primary node (`scaling` or `normalization`) to a classifier root (`logit` or `knn`). Search graphs use pinned defaults. The separate parity case sends `{"C": 0.75}` to `logit`. |
| Individual | Stable run-local submission ID, graph, generation or evolution step, available parent IDs, and terminal evaluation outcome. Only submitted individuals receive an attempt ID. Rust offspring have a parent ID. |
| Evaluation outcome | Success contains a finite fitness equal to the negative of weighted F1, in `[-1, 0]`, and row-aligned validation predictions. Failure contains a stage and reason. A measured zero is valid. Every submission has one outcome after reconciliation. |
| Final refit | Winner's ID and graph, the 142 training-plus-validation row IDs, all 36 test predictions by row ID, test F1 in `[0, 1]` and refit and prediction/scoring timings. If refit or scoring fails, record the failure separately from the already selected validation winner. A run without a winner or interrupted during search has no refit. |
| Run manifest | FEDOT and GOLEM revisions and actual import paths, irongolem revision and dirty status, Rust build profile, host, interpreter and installed dependency versions, dataset fingerprint, exact split row IDs, catalogue, model settings, fit and search seeds, thread settings, optimizer policies and budgets. |
| Search record | Ordered submitted outcomes, populations and lineage, pre-submission rejections, reused scores, ignored reply IDs, counts, stop reason, winner, and time-stamped best validation F1 by attempt. Report full failures as well as successes. `attempted = successful + failed`. At most 12 attempts and 5 evolution steps. Track where a failure occurred and whether the fit was started. |

Use sorted original row IDs within each split and for final training. Hash the
Wine features as contiguous little-endian float64 bytes followed by the
targets as contiguous little-endian int64 bytes, using SHA-256. Store each
phase's fit and scoring row IDs so the test can check ordering and leakage.
Validation and test targets are supplied to the metric after prediction.
Fitted operations and test targets stay in Python.

Rank by ascending validation fitness, breaking ties by earliest submission.
A matching graph on a new individual can receive its own evaluation. Reusing
an unchanged individual's score does not create an attempt. Label results
and winning graph comparisons use operation names, supplied parameters and
edges after graph normalization, with original row IDs for prediction checks.

## Timing

Use monotonic elapsed times in seconds. Record startup through the ready
message separately from search wall time, and record final refit and test
scoring separately. Within search, publish these fields.

| Field | Definition |
| --- | --- |
| `fit_seconds` | Time in FEDOT model and preprocessor fitting, including the training-side merge. |
| `score_seconds` | Time in FEDOT prediction, label alignment and metric calculation. |
| `evaluation_other_seconds` | Evaluator work outside fitting and scoring, including input and graph conversion and verification. |
| `exchange_seconds` | Rust round-trip time less measured Python batch work for completed replies. Includes serialization, pipe exchange, and scheduling. Use zero for GOLEM's in-process evaluation. |
| `evolution_seconds` | Time outside the evaluator/dispatcher windows in the search loop. GOLEM dispatcher overhead such as cleanup is retained in a separate field. |
| `search_other_seconds` | Search setup, reporting within the search window and any otherwise unattributed time. |

Record measured failed exchanges even if child timings and fit counts become
unavailable. Keep unknown work explicit. Retain the raw timings used for
subtraction and document each residual so the breakdown does not double-count.
Timestamp the batch when its results become available to each optimizer. A
plot or table can then show best observed validation F1 after each attempt
and against elapsed search time. Use individual-level fit logs to report
actual work. Normalize repeated Rust reports by removing timings and generated
UIDs and compare the graph sequence, outcomes, counts and winner with fitness
tolerance `1e-8`.
