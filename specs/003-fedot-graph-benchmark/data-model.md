# Branching benchmark data and run records

| Record | Fields and invariants |
| --- | --- |
| Development manifest | FEDOT and GOLEM revisions, source and split SHA-256, class mapping, feature schema, partition digests and the ordered run schedule. Training and validation contain the exact 1,164 and 388 source IDs in the spec. |
| Test partition | Separate feature and label files, each keyed by the same 389 ordered source row IDs. Only the scorer receives their location. It verifies the recorded digests when it opens each file. |
| Pipeline graph | Node operation names and parameters, parent-to-child edges, and canonical graph ID. The ID has no run-local node UID. Different sharing structures stay distinguishable. |
| Graph catalogue | Version, policy, canonical graphs keyed by ID, sorted destination IDs per edit family, and the six starting IDs in spec order. The catalogue contains exactly 1,110 graphs. Both drivers tie their reports to the same catalogue digest. |
| Individual | Run-local ID reserved on submission, graph ID, evolution step, available parent IDs, edit name and terminal outcome. Initial individuals have no parent or edit. |
| Evaluation result | Finite validation fitness in `[-1, 0]` with row-aligned labels, or a staged failure. Keep the requested row sets, actual fit counts and timings. Unknown work after evaluator interruption remains unknown. |
| Run record | Driver and seed, environment and input fingerprints, all submitted outcomes, fit and reuse counts, rejected candidates, steps, checkpoint history, stop reason and selected validation winner if available. |
| Frozen selection | All 20 terminal records with record digests, the common best starter, each run's selected graph or no winner, and the applicable dataset, catalogue and schedule digests. The freeze command emits an independent receipt with the selection SHA-256. |
| Holdout result | Canonical graph ID, refit and prediction events, 389 predictions by row ID, independently checked weighted F1, and timings. Keep failures attached to the frozen graph. Fitness and winner records remain sealed. |

The scorer refits each distinct selected graph and the common starter on
1,552 development rows. A graph selected more than once can share its
post-selection score. The comparison links each run to the scored graph
and computes validation and test differences from the same starter.

## Timing and matched checkpoints

Record search wall time, elapsed time when a dispatch result becomes
available, evolution time, request exchange, FEDOT fit and score time,
and other dispatcher time. Keep catalogue load and final refit, test
inference and scoring out of search wall time. Report the first N
submissions by attempt ID at each checkpoint. If a batch crossed a
checkpoint, use the time when those results became visible and record the
number of attempts visible at that boundary. Actual fit and node-fit totals
remain alongside wall times.

Report raw validation and test differences for all available runs. Only
retain a seed in the paired 60-attempt analysis when both drivers meet
that attempt count and have a test score. In each class-stratified bootstrap
replicate, resample one set of test indices and use it for the starter and
all winners together.
