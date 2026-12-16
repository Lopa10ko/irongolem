# Implementation plan for cross-validation winner selection

**Branch** `feat/port-golem-optimiser` · **Date** 2026-12-08 · [Specification](spec.md)

## Summary

Reuse the branching benchmark's Rust optimizer, native GOLEM driver and
pinned FEDOT DAG evaluator. Give each submitted individual five fresh fold
fits. Freeze both datasets' winners before either test set is read, then
compare the frozen graphs with the best starter on each dataset.

## Technical context

| Item | Choice |
| --- | --- |
| Rust | Workspace Rust 2021, Rust 1.85. Call the existing bounded optimizer and subprocess worker. |
| Python | Python 3.10, scikit-learn 1.6.1 and the existing dependencies. FEDOT `d1875e7a1ba49c94d13c51d97ec78829bf459ca8` and GOLEM 0.5.0 `2ee6d82b9e4846598020e39d5f052bef2669a7e7`. |
| Workload | The branching catalogue SHA-256 `bd0afb95942f9339d20b9603f7fb3e3520710ae6890ffc6b602f54f15baf5092`, six ordered starters, fit seed 42, population six, one CPU worker and one model thread. |
| Scale | Two datasets, ten paired search seeds each and 300 fit slots per run. Each run has at most 60 submissions and nine evolution steps. The suite has 40 scheduled runs and up to 12,000 search fit slots. |
| Storage | Index-only fold pins in [data](../../benchmarks/004-cv-winner-selection/data/). Runtime inputs and results in `benchmarks/results/fedot-cv-benchmark/`. Separate protected test features and labels outside the search directory. |
| Verification | Model-free partition checks, live five-fold DAG parity, fit accounting and interrupted evaluations, freeze and test access checks, then the matched report. |

## Pinned datasets and folds

| Dataset | Development / test | Validation rows per fold | Independent test unit |
| --- | ---: | --- | --- |
| UCI Human Activity Recognition Using Smartphones | 7,352 / 2,947 | 1,362 · 1,511 · 1,613 · 1,425 · 1,441 | Subject. All nine official test subjects remain held out. |
| UCI Predict Students’ Dropout and Academic Success | 3,539 / 885 | 708 · 708 · 708 · 708 · 707 | Student record in the published file. |

The [source pins](../../benchmarks/004-cv-winner-selection/data/sources.json) give download locations and archive
and member hashes. [HAR folds](../../benchmarks/004-cv-winner-selection/data/har-folds.json) and
[student outcome folds](../../benchmarks/004-cv-winner-selection/data/students-folds.json) fix every held-out and
validation row by source ID. The fitting IDs of a fold are the other
four validation lists combined. Verify both fingerprint and membership
on replay. The sources and fold rules are in [research.md](research.md).

## Design

### Prepare inputs and verify folds

Add a CV preparation mode beside the current single-split benchmark.
Read only the admitted source archives and use the exact repeatable
feature extraction in the data pins. Keep the existing separate
development, test-feature and test-label files. Store HAR subject IDs
for split validation and the test bootstrap. Supply them as metadata.
Retain existing single-split manifests and CLI behavior.

### Evaluate five independent fits and count the work

Extract explicit fitting and scoring row arguments in `evaluator.py`
and reuse `DagExecution`. Start a new execution and restore fit seed 42
for each fold. Record a root invocation immediately before the root
operation's fit call. Check aligned fold labels, then pool and score
the predictions from all five folds. A malformed or failed fold makes
the individual unscored. Preserve its fold records and reserved slots.

Keep the bounded search and native GOLEM selection and inheritance.
An accepted batch of up to six new individual IDs reserves five slots
per ID before dispatch. Allow another submission only with five slots
available. Preserve the existing 1 MiB subprocess frame limit by
returning labels in the order of the pinned fold rows and recording
fold fingerprints and counts. Keep individual timings and fold status
in both drivers' reports. An interrupted or unreadable result leaves
unknown actual fit counts visible and disqualifies the affected pair
from the primary endpoint.

Before measured search, compare the live Rust worker and native GOLEM
path with direct pinned FEDOT calls on fixed starter, deep and branching
DAGs. Run that gate with the test files absent. The
[interface contract](contracts/cv-benchmark.md) defines the compact records
and rejection checks.

### Freeze across the suite and score once

Read all 40 terminal records, recompute starter agreement and winner
selection, and persist one suite receipt covering both datasets and the
digest of every run. When a dataset lacks a shared starter, record the
reason and leave that comparison unavailable. Verify the complete
receipt and inputs before test refits. Keep the scorer separate from
the search entry points.

Refit each distinct selected graph once per dataset on the full development
partition. Finish all recorded refit attempts before reading either test
feature file. Save both sets of predictions and errors before reading any
test labels. Keep timestamps and per-graph fit and score records. Reuse
the existing holdout digest and row-alignment checks.

### Decide from the saved evidence

Compare weighted F1 gains over the same best starter. Use the specified
paired seed and test-unit resampling, including subject resampling on
HAR. Report shared charged-slot checkpoints and whether they also match
on actual root fits. Apply the reliability decision to the complete
paired cohort only. Keep partial runs, failed refits and any positive
results on just one dataset visible in the report. Cover those cases
with synthetic report fixtures before opening the real holdouts.

## Constitution check

| Principle | Design check |
| --- | --- |
| I. Behavior has a source | Software, graph and data pins are recorded. Direct FEDOT fold checks anchor evaluator behavior. |
| II. Rust owns graph search | The library still owns Rust selection and mutation. CV and FEDOT evaluation stay in the pilot. |
| III. Verify through the normal entry point | Gate measured runs on the live worker and native GOLEM checks. Exercise malformed folds and interrupted batches. |
| IV. Measure speed at the same work and quality | Match both caps and inspect actual fit counts and quality at common checkpoints. Keep final refit work separate. |
| V. Keep decisions and work in the repository | [Tasks](tasks.md) name paths and checks. [Progress](progress.md) records work and evidence by phase. |
| VI. Use the GOLEM glossary | The [glossary](../../docs/GOLEM-GLOSSARY.md) governs terminology and implementation assignments. |

## Project structure

| Path | Planned work |
| --- | --- |
| `benchmarks/fedot_pilot/{cv_data.py,frozen_data.py,test_cv_data.py}` | Validate the source pins, build the partitions and validate declared groups and folds. |
| `benchmarks/fedot_pilot/{evaluator.py,dag_evaluator.py,test_cv_evaluator.py}` | Per-fold fitting and predictions, pooled F1, root fit accounting and independent parity. |
| `benchmarks/fedot_pilot/{main.rs,worker.py,baseline.py,test_baseline.py}` | Add a CV profile to the existing Rust and native GOLEM paths without changing search policy. |
| `benchmarks/fedot_pilot/{cv_benchmark.py,test_cv_benchmark.py}` | Preparation and parity CLI, suite receipt, sealed scorer, paired comparison and failure fixtures. |
| `specs/004-cv-winner-selection/{data-model.md,contracts/cv-benchmark.md,quickstart.md}` | Evidence shape, CLI and wire contract, and verification commands. |
