# Feature Specification: Share Rust CV evaluations across restarts

- **Status** Implemented and verified on two live paired trials
- **Budget** Five 60-second searches plus one 30-second confirmation per arm and trial

Spec 010 found earlier-restart matches for 18,228 of 23,790
successful MovementAAL evaluations and 10,171 of 16,011 UJI evaluations.
The saved fold predictions and fitness matched for every repeat.
[Spec 010 protocol](../010-blocked-promotions/spec.md) ·
[GOLEM glossary](../../docs/GOLEM-GLOSSARY.md)

## User Scenarios & Testing

### User Story 1 - Reuse the evaluation of a graph (P1)

When a new Rust restart proposes a graph already successfully evaluated in
the same trial, the optimizer receives the same fitness and row-aligned fold
predictions. The optimizer starts a fresh population with the assigned seed
in every restart.

**Independent check.** Evaluate one graph live through FEDOT, then request the
same graph in a later restart. Match the fitness, fold row fingerprints and
predictions exactly. Verify zero new root fits and node fits for the hit.

### User Story 2 - Compare both Rust policies at equal time (P1)

Run current Rust with its existing per-restart evaluator and Rust with reuse
across restarts. Fix the data, search seeds, best starter, graph catalogue,
fitter, metric, CPU resources and finalist rules before measuring either arm.
Give each arm five individual 60-second grants and 30 seconds for shortlist
construction, finalist fitting and scoring. Cache work counts against search
time.

**Independent check.** Replay both arms on each of two fresh datasets with
group-disjoint search folds, a reserve and a separate holdout. Verify the
cutoffs, arm order, work counters and winner selection from the saved evidence.

### User Story 3 - Compare reserve results with sealed holdouts (P1)

Freeze all shortlists before either reserve is opened. Refit each shortlisted
graph on the search rows, score it on the reserve, and select the best
on-time reserve score. Prefer the starter in ties. Freeze every winner
and both starters and report the paired development results.

**Independent check.** Replay the recorded decisions and both comparisons
using development evidence alone. Verify that neither holdout was opened
after staging, including after the winners were frozen.

### Edge Cases

- A miss performs an ordinary FEDOT evaluation. Only a fully scored,
  on-time result from a valid earlier restart can populate the cache.
  Partial, failed, late or interrupted outcomes supply no result.
- An empty or invalid predecessor supplies no hit. A changed receipt,
  workload, or source identity prevents the affected comparison from being
  accepted. Restart 1 is cold. Each trial, dataset and arm starts isolated.
- A hit has a new individual ID and current admission and completion
  times. Its source graph, earlier restart and source evaluation are recorded.
  Deadline misses count as incomplete even if a cached payload was available.
- Confirmation always runs its own fits. Missing valid starter or finalist
  scores use the existing shared fallback rules and are explicit in the report.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-001 | Keep Rust in charge of evolution and reuse. Keep FEDOT responsible for fitting and scoring misses and finalists. Bind reuse to the exact graph, partition and fold fingerprints, fit seed, evaluator and policy. |
| FR-002 | Admit and complete hits through the normal timed Rust path, with source evidence and zero new physical fits. Cache initialization, loading and lookup run inside the relevant 60-second grant. |
| FR-003 | Use two previously unused classification datasets with explicit groups and reproducible, pinned assignments. All classes must appear in every partition and each of the five search folds. Groups linked by exact predictor duplicates stay together. |
| FR-004 | Run matched 330-second arms with identical seeds and budgets, alternating arm order by dataset and trial. Select a single comparator starter per dataset by search CV weighted F1 before measured search. |
| FR-005 | Use the same ordered shortlist rule for both arms. Freeze the complete set of shortlists before opening reserve. Disable holdout scoring for the benchmark and keep both holdouts sealed throughout. |
| FR-006 | Report admissions, completions, hits, fresh evaluations, failures, actual root and node fits, distinct graphs and distinct CV prediction vectors. Report reserve weighted F1 mean and median, paired differences and wins against the best starter. |

### Key Entities

- **Cache entry** The validated search CV evaluation of one graph in a
  previous restart of the same arm and trial. It includes row-aligned fold
  predictions and fitness.
- **Physical work** A FEDOT fit invocation in this window. A reused
  evaluation remains a completed evaluation and consumes elapsed time.
- **Paired trial** One current Rust arm and one cache-enabled Rust arm on
  the same dataset and search seeds. Each has its own search and confirmation
  records.

## Success Criteria

### Measurable Outcomes

- **SC-001** A real second-restart hit matches a fresh evaluation and
  consumes zero new fits. Verify misses, changed provenance, invalid
  predecessor evidence and cutoff behavior with deterministic regressions.
- **SC-002** Replay a full paired trial on each pinned dataset at
  5×60s + 30s per arm, with independent coverage and physical-fit counts.
- **SC-003** Freeze all winners with both holdouts sealed and independently
  reproduce reserve scores and paired outcomes.
- **SC-004** The measured policy goal is higher distinct CV prediction
  coverage at equal time with paired mean and median reserve differences
  at or above zero. Record adverse and mixed outcomes. Also report distinct
  graphs, actual fit counts and starter wins to show how the budget was spent.

## Assumptions

The control is the existing `distinct-v1` search with a fresh evaluator per
restart. Both arms use the Spec 009 diversity-aware shortlist (the starter
and up to three challengers) and reserve-only selection. Use the same pinned
FEDOT/GOLEM revisions, four-fit cap, weighted F1, one worker, one model thread
and process-group cleanup contract as Spec 010. The implementation benchmark
uses one paired trial per dataset to verify live behavior. Its measured
outcomes are development evidence from one frozen split per dataset.
