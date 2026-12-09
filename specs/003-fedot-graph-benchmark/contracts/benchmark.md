# Branching benchmark contract

## Data and catalogue inputs

`prepare` verifies the Steel Plates source and split fingerprints in the
spec. It creates a development directory with a manifest and
`development.npz`, and a separate sealed directory with
`test-features.npz` and `test-labels.npz`. The development manifest records
the hashes of both test files. The ordered run schedule contains seeds
1–10 for both drivers and the common resource settings.

`catalogue` writes `graph-catalogue.json` with the six starter IDs, 1,110
graph records and the legal destinations of each edit. Canonicalize
from the classifier root. Distinct operation names give its parents a
stable order, and each preprocessing path has at most one incoming
parent per node. Assign indices by that traversal, preserving references
to the same shared node. FEDOT's execution order for parent feature
blocks follows the pinned native ordering by descriptive ID.

| Edit family | Legal proposals |
| --- | --- |
| Replacement | Replace one operation within its role and retain its edges. |
| Insertion | Insert a preprocessor along an existing edge, replacing the edge with a two-edge path. |
| Removal | Remove a preprocessor, reconnect its parent to its children when it has a parent, and verify the resulting graph. |
| Branch | Add a second edge to the root from an existing preprocessor or from a new preprocessor with zero or one parent. Remove a root parent edge and prune nodes that can no longer reach the root. |

Keep only verified graphs and remove duplicate destinations within each
edit family. Sort destination IDs for reproducible sampling. For each
mutation, sample uniformly among families with legal destinations, then
uniformly among the chosen family's destinations. The registry gives the
same choices to the two drivers. Each drives its own sampling and
selection.

## Search and evaluation

Use the [pilot's request envelope](../../002-fedot-classification-pilot/contracts/fedot-evaluation.md)
with the branching profile. Bind the worker's ready manifest to the
development split and graph catalogue fingerprints. The branching worker
accepts development evaluation requests and rejects refit requests.
Replies add fit counts by node and per-stage timings to the aligned
validation result. Parent and edit provenance come from the optimizer.

The CLI writes one terminal run record per driver and seed. Submitted IDs
are contiguous in attempt order. The initial six have IDs 0–5 in starter
order in a normal run. The winner points to the earliest submitted ID
among successful evaluations with the best score. An interrupted or
unsuccessful run retains all available observations and its stop reason.
A scored starter with a conflicting outcome in another run blocks
selection of a shared starter.

## Freeze, refit, score and compare

1. **Freeze.** Read the 20 terminal run records and verify the schedule,
   data and catalogue fingerprints, starter agreement and winner
   selection. Write each raw run's digest and the chosen graph IDs to
   `selection.json`. Emit its SHA-256 to a separate receipt before
   giving the scorer any holdout paths. Refuse an incomplete schedule
   or inconsistent selection.
2. **Refit.** The scoring command receives the selection receipt, the
   current run records and both data directory paths. Verify the digest
   and input bindings and refit the distinct frozen graphs, including
   the starter, using development data. Record completion or failure for
   each fit before opening either test file.
3. **Score.** Verify and open the test feature file after refitting. Compute
   and persist all successful predictions by row ID, then open and verify
   the label file. Score those predictions with pinned FEDOT F1. Record
   the order and times of freeze, refit, opening the feature file,
   prediction completion and opening the label file.
4. **Compare.** Use the frozen selection, raw run records and final scores.
   Publish per-seed validation and test differences to the starter,
   unavailable comparisons, paired checkpoints, and the spec's bootstrap
   interval for the eligible cohort. The selection record stays immutable.
