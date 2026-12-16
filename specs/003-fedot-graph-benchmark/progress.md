# Branching FEDOT benchmark progress

- **Stage** Implemented, benchmarked and verified against the acceptance criteria.
- **Integrated revision** Local working tree on `feat/port-golem-optimiser` at
  `83c8ded491d24876612ca9b810a88de3aa796887`. The pinned FEDOT and GOLEM
  checkouts from the spec were used directly. The glossary stayed unchanged.
  No Understand Anything graph was available. Verification used the source
  and live execution.
- **Ownership** The orchestrator implemented the DAG evaluator, Rust search
  path, freeze, scorer and comparison. The authorized Sol subagent implemented
  the graph catalogue and native GOLEM run path. The orchestrator ran the
  integrated benchmark.

## Live DAG parity

The release Rust driver called the pinned FEDOT evaluator for the deep chain,
polynomial starter, separate branches and shared-ancestor DAG on synthetic
rows and the frozen Steel Plates development split. The direct-operation
oracle matched the root feature matrices, every row-indexed prediction and
weighted F1 for the original and shuffled cases. Every shared node fit and
predicted once within its graph. The worker rejected missing and duplicate
row IDs, conflicting fitting targets and scoring rows with targets. The
sealed directory was outside the benchmark output directory throughout
parity and search.

[Synthetic evidence](../../benchmarks/results/fedot-graph-benchmark/dag-parity-synthetic.json) ·
[Steel Plates evidence](../../benchmarks/results/fedot-graph-benchmark/dag-parity-development.json)

## Matched budgets

Both drivers completed 600 submissions across ten seeds, with exactly
60 submissions and nine evolution steps per run. All submissions scored
successfully. Each driver produced deeper linear graphs and branching
graphs with recorded lineage in seed 1. The shared catalogue has 1,110
graphs and 14,618 directed edits. The pinned FEDOT verifier accepted
all 1,110 graphs without fitting, and catalogue regeneration was
byte-identical. Rust performed 2,079 node fits and GOLEM performed 1,958.
Mean search time was 4.54 s for Rust and 8.59 s for GOLEM on this host.
The drivers have different policies for retaining individuals, and the
GOLEM path spent a mean 4.62 s in dispatcher overhead.

The first development-only run set revealed that FEDOT's nested operation
seed came from the GOLEM search seed. The freeze rejected the mismatched
starter. The evaluator now fixes and restores that seed around every
evaluation, and all 20 official runs agreed on the starter scores.
No holdout was opened for the rejected run set.

[Run records](../../benchmarks/results/fedot-graph-benchmark/runs) ·
[Catalogue](../../benchmarks/results/fedot-graph-benchmark/graph-catalogue.json)

## Sealed holdout

- Source split SHA-256 `3a2b074a48033af17a56167f8aaf1f9dcab4ab53536ae4d3a8d3a058d53ba8fc`
- Catalogue SHA-256 `bd0afb95942f9339d20b9603f7fb3e3520710ae6890ffc6b602f54f15baf5092`
- Selection SHA-256 `cfe9d9cee00f70f48dcedbe6b052e0d2ea3caf9616c9f301642796d3c734a813`

The scorer verified the frozen receipt and the digests of all 20 terminal
records, refit 13 distinct graphs on 1,552 development rows, then opened
test features. It persisted all 389 row-aligned predictions per graph before
opening the test targets. Every FEDOT score agreed with an independent F1
calculation within `1e-8`.

The pin check rejected the first scorer startup before any test access.
The subsequent threading audit found BLAS loaded before its thread-limit
environment was set. The official scorer applied and verified one thread
in every detected model-library pool. It reused the same frozen selection,
refit the same graphs, and produced byte-identical test predictions.

[Frozen selection](../../benchmarks/results/fedot-graph-benchmark/selection.json) ·
[Test scores and timestamps](../../benchmarks/results/fedot-graph-benchmark/test-results.json) ·
[Independent audit](../../benchmarks/results/fedot-graph-benchmark/independent-audit.json)

## Gains over the best starter

The best starter, `scaling → poly_features → logit`, scored 0.733407 on
validation and 0.741101 on the test set. Rust improved on validation in
10 of 10 runs and GOLEM in 6 of 10. On the shared test set Rust lost all
10 comparisons, and GOLEM lost six and tied four. The mean test differences
were −0.014179 for Rust and −0.006418 for GOLEM. Both 95% class-stratified
bootstrap intervals include zero. These results cover a single fixed split.

[Full comparison and common checkpoints](../../benchmarks/results/fedot-graph-benchmark/comparison.md)

## Acceptance audit

| Requirement | Integrated evidence |
| --- | --- |
| FR-001 | Matched split, catalogue, ordered starters, software revisions, fit seed and CPU settings in 20 run manifests. |
| FR-002 | Rust and GOLEM independently select parents and edits. Seed 1 has a successful new deeper linear graph and branching graph from each. |
| FR-003 | The live synthetic and Steel Plates parity records match the direct pinned operation oracle and reject the four invalid row cases. |
| FR-004 | Both drivers reached every common checkpoint. Raw run records reconcile counts, limits, and earliest best selection. |
| FR-005 | Test files were absent from the evaluation path through winner freeze. Scoring and comparison bind raw run digests to the frozen receipt. |
| FR-006 | The full comparison gives per-seed validation and held-out differences, wins, ties, losses and the prespecified intervals. |
| FR-007 | The comparison and raw run records preserve work counts, phase timings and the observation history. |
| SC-001–SC-004 | All four benchmark acceptance criteria passed. Ten paired seeds qualified for the held-out comparison. |

## Repository checks

- The serial workspace suite passed 179 tests, including 17 bounded search
  tests and five Rust worker tests. The suite retained 17 existing ignored
  tests. Formatting, release build and strict Clippy for irongolem,
  test-support and the benchmark crate passed.
- Workspace-wide strict Clippy reports 31 diagnostics in existing
  `irongolem-tests` fixtures, including intentionally unfinished
  `assert!(false)` stubs.
- All 31 Python tests passed across the DAG, frozen split, graph catalogue,
  GOLEM dispatcher, seal, comparison and legacy evaluator suites. The
  direct Wine operation oracle and seed 1 Wine and Dry Bean pilot runs passed.
- An independent weighted-F1 calculation checked all 1,200 validation
  records. The largest difference from the saved FEDOT values was
  `2.22e-16`.

[Check logs](../../benchmarks/results/fedot-graph-benchmark/checks)

## Second Steel Plates split

The rerun pins test seed 44 and validation seed 45 with row assignment
SHA-256 `f35cf0edc71157ad153cb940aabe997e5b0cbbff02ea19d3bc8e1c3156f5d58e`.
The 389-row holdout shares 87 row IDs with the first split. Both drivers
used the original catalogue, pins, fit seed and search budget.

Live DAG parity passed before the measured searches. All ten seed pairs
finished 60 submissions each in nine steps. The scorer verified selection
receipt `e44c87acf29e49e8b03b9464d4397ae2c590d1a0f3d93e195d694946291f2b54`,
refit 14 graphs on the development rows, then opened the test features.
It saved the predictions before opening the test labels. Independent F1
checks matched all validation and test scores within `1e-8`. The updated
split tests verified both pinned splits and rejected swapped split metadata.

The best starter, `scaling → poly_features → logit`, scored 0.739716 on
validation and 0.684053 on test. Rust won 9 of 10 test comparisons and tied
one, with a mean gain of +0.004338. GOLEM won four, tied two and lost four,
with a mean gain of +0.001510. Both 95% bootstrap intervals include zero.
Both mean test gains changed sign from the first split.

[Second-split comparison](../../benchmarks/results/fedot-graph-benchmark-split-2/comparison.md) ·
[Frozen selection](../../benchmarks/results/fedot-graph-benchmark-split-2/selection.json) ·
[Independent audit](../../benchmarks/results/fedot-graph-benchmark-split-2/independent-audit.json)

## Optical Recognition of Handwritten Digits

The fresh-dataset run uses the 64 numeric features and ten classes from
UCI's `optdigits.tra` and `optdigits.tes`. The latter contains 1,797 samples
from writers absent from the development set. The data audit found zero
duplicate feature vectors across the 5,620 rows. Stratifying the official
training file with seed 43 gave 2,867 train and 956 validation rows.
[UCI source](https://doi.org/10.24432/C50P49)

- Source SHA-256 of concatenated raw `optdigits.tra` and `optdigits.tes`
  `ff5bdca1a597fde4361854eeec741dc671a97633a1de46f1ac23fc173f95306b`
- Row assignment SHA-256
  `fe67ef208302f2c43797c6bd15628ca0382b5ca2e62b6ba4132044024537a7f2`

The Rust–FEDOT boundary passed live DAG parity on the new development
partition before search. Both drivers reused the Steel Plates catalogue,
software revisions, fit seed, single-thread CPU settings and 60-attempt
budget. The publisher's test partition stayed outside the benchmark
directory through the search.

All ten seed pairs reached 60 submissions each in nine evolution steps.
The scorer verified frozen selection receipt
`b0f5433aff466a5ffa779d852408b11c109dc4c59628cdf08bdeab47e054fdd0`.
FEDOT refit the three distinct frozen graphs on all 3,823 development
rows before opening test features and persisted all predictions before
opening test labels. Independent F1 checks matched all 1,200 validation
scores and all three held-out scores within `1e-8`.

The best starter, `normalization → knn`, scored 0.987463 on validation
and 0.978862 on test. The two evolved winning graphs produced identical
test predictions and both scored 0.970488. Rust improved on validation
in all ten runs and lost all ten held-out comparisons. GOLEM improved
on validation in four runs, lost those four on test, and retained the
starter in the other six. Mean test differences were −0.008374 for Rust
and −0.003350 for GOLEM. Both 95% test-row bootstrap intervals stayed
below zero. This dataset gave a different outcome from the positive
mean gains on the second Steel Plates split.

Ten targeted Python tests passed. The two previous Steel Plates reports
were regenerated from their original frozen receipts and saved
predictions and reproduced their gains.

[Optical Digits comparison](../../benchmarks/results/fedot-graph-benchmark-optdigits/comparison.md) ·
[Frozen selection](../../benchmarks/results/fedot-graph-benchmark-optdigits/selection.json) ·
[Independent audit](../../benchmarks/results/fedot-graph-benchmark-optdigits/independent-audit.json)
