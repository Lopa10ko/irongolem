# Spec 023 · Structural variation · 2026-12-16

**Spec 023 finished faster in 359 of 360 measured pairs.** The median
paired time reduction was 21.22%. Peak resident memory fell in 318 pairs,
tied in 10 and rose in 32. Every search at population 512 ran faster and
used less peak memory. Both releases produced identical search results.

[Explore all 72 settings](../../benchmarks/023-structural-variation/profile.html) · [Per-setting CSV](../../benchmarks/023-structural-variation/data/summary.csv) ·
[Overall and large-search results](../../benchmarks/023-structural-variation/data/overall.json) · [Reproduction](quickstart.md)

## Complete searches

Each cell shows **022 → 023**. The first four columns of measurements
summarize the two releases separately, each over 120 searches per
workload. Each pair uses the same workload, population, starting length,
seed and backend.

| Workload | Mean time, ms | Median time, ms | Mean peak RSS, MiB | Median peak RSS, MiB |
| --- | ---: | ---: | ---: | ---: |
| Structural mutation | 106.23 → 80.50 | 58.76 → 44.10 | 21.58 → 21.28 | 17.44 → 17.37 |
| Subtree crossover | 80.24 → 67.49 | 42.60 → 36.45 | 20.09 → 19.73 | 17.34 → 17.18 |
| Mixed | 146.09 → 113.23 | 83.81 → 62.43 | 22.07 → 21.47 | 17.91 → 17.78 |

For the [decision rules](spec.md#interpretation), compute the ratio,
time reduction and RSS saving within each seed pair before taking the
median. Subtracting the separate medians above can give different values.

| Workload | Median speedup | Median time saved | Faster pairs | Median peak RSS saved | Peak lower / tied / higher |
| --- | ---: | ---: | ---: | ---: | ---: |
| Structural mutation | 1.315× | 23.94% | 120/120 | 176 KiB | 99 / 5 / 16 |
| Subtree crossover | 1.186× | 15.70% | 119/120 | 248 KiB | 105 / 3 / 12 |
| Mixed | 1.291× | 22.56% | 120/120 | 288 KiB | 114 / 2 / 4 |

Both median criteria passed in each workload. All 72 settings had a
positive median time saving. The only slower search was asynchronous
Metal crossover at population 32, 6–8 nodes, seed 3. It went from
11.976 to 12.720 ms. Peak RSS increased in 22 pairs at population 32
and 10 at 128. The largest increase was 256 KiB for structural mutation
at population 32, 6–8 nodes, eight CPU workers, seed 1. All observations
remain in the analysis.

## Population 512 with 16–18 starting nodes

All 60 pairs here improved on both metrics. Each row covers five seeds
on four backends. Reported RSS is the process high-water mark through
the end of search, including backend setup. The timer starts immediately
before optimizer construction and stops when the final choices return.
It includes preparing scoring copies, transfers, dispatch and drain.

| Workload | Mean time, ms | Median time, ms | Mean peak RSS, MiB | Median peak RSS, MiB | Median paired RSS saved |
| --- | ---: | ---: | ---: | ---: | ---: |
| Structural mutation | 322.47 → 239.48 | 323.69 → 238.06 | 40.78 → 39.70 | 40.88 → 39.80 | 1.047 MiB |
| Subtree crossover | 229.58 → 190.60 | 231.51 → 189.77 | 34.78 → 33.82 | 34.78 → 33.95 | 0.938 MiB |
| Mixed | 398.34 → 307.03 | 398.59 → 307.69 | 39.78 → 38.42 | 40.02 → 38.45 | 1.336 MiB |

## Parity and measured work

The [preflight](../../benchmarks/023-structural-variation/data/preflight.jsonl.gz) verified 24 searches before
the [matrix](../../benchmarks/023-structural-variation/data/matrix.jsonl.gz) started. A fresh control used the
71 verified 022 source hashes. Both releases used identical
[profiling code](../../benchmarks/023-structural-variation/workload.patch), [counters](../../benchmarks/023-structural-variation/events.rs) and
[scoring adapter](../../benchmarks/023-structural-variation/scoring.rs). Each release ran first 180 times,
45 per backend. Of 864 matrix searches, 144 were warm-ups and 720
were measured. There were no skipped measurements or failed evaluations.

Across all 108 workload, size, length and seed combinations, both builds
and all four backends matched on the ordered raw graphs and evaluation
copies, scores, accepted edits, attempts, submissions, inherited results,
batches, cache entries, histories, intermediate lineage and Pareto fronts.
The three matching seed 1 preflight cases replayed in the suite.
Metal buffers peaked at 320 KiB within the shared 1 MiB cap.

These totals count measured searches once per release, including all
four backends. Only the evaluator's copy can change operation names.
Raw graphs determine membership in the cache and remain in the history.
The cache was initially empty. Each search scored every pending request,
including duplicates. Inherited fitness avoided some crossover evaluations.

| Workload | Evaluated | Adapted copies | Inherited | Accepted mutations | Accepted pairs | Map conversions 022 → 023 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Structural mutation | 186,416 | 114,240 | 0 | 159,536 | 0 | 178,428 → 0 |
| Subtree crossover | 158,352 | 0 | 29,808 | 0 | 65,736 | 164,420 → 0 |
| Mixed | 181,236 | 94,032 | 0 | 154,356 | 78,232 | 365,144 → 0 |

Mean time spent producing offspring fell from 75.51 to 53.11 ms across
all measured searches, accounting for about 22.40 ms of the 23.78 ms
mean reduction. Both builds performed the same work. The optimization
combines copy, traversal and storage changes, so the comparison cannot
identify the individual contribution of each change.

## Interpretation and next step

Keep the optimized operators and the CPU default. The three workloads
use arithmetic DAGs on one M3 Pro with at most 32 nodes. The same seeds
are reused across backends. These are local measurements with five
paired seeds per setting. They do not predict training speed or F1.
In particular, the device limit keeps these DAGs below the point where
the packed child list switches to a map. The next useful check is to
measure edit costs across that 64-link boundary on wider CPU graphs.

## Implementation

- [Mutation](../../crates/irongolem/src/golem/optimisers/genetic/operators/mutation.rs)
  reuses the per-population buffers to copy closed DAGs for insertion,
  deletion and edge addition. A private, named DAG can try insertions on
  one copy. An unsuccessful insertion leaves it untouched. A successful
  insertion adds a reachable node. The public insertion function and
  fallback retain their original comparison for other inputs. Structural
  edits still go through the verifier, even when the topology was valid
  before the edit.
- [Edge addition](../../crates/irongolem/src/golem/optimisers/genetic/operators/base_mutations.rs)
  reuses the node list and cycle result during failed attempts. It visits
  shared ancestors once per reachability check. Layer sampling still
  preserves path multiplicity.
- [Subtree exchange](../../crates/irongolem/src/golem/optimisers/genetic/gp_operators.rs)
  moves the private copy of the first donor into the second graph.
  [Replacement](../../crates/irongolem/src/golem/dag/linked_graph.rs)
  registers the copied subtree in preorder. Only its root can already
  have children in the recipient. Pruning removes links to and from
  deleted nodes in one pass, including the previous rule for shared
  ancestors. Sorting reuses the root lookup. Traversal keeps a single
  ordered result and cycle detection keeps one state per UID.
- [Child lookup](../../crates/irongolem/src/golem/dag/linked_graph/children.rs)
  keeps small edits in the packed list. Inserting past 64 links promotes
  the list to a map to bound the number of entries moved per edit. This
  is an engineering limit. It has not been tuned.

## Verification

The [seven tests](../../irongolem-tests/tests/unit/optimizers/gp_operators/structural_variation.rs)
passed on both the restored 022 and current library. They cover one-sided
depth limits, shared ancestors, repeat links, sibling and parent isolation,
callbacks retaining rejected candidates, empty factories, child order on
both sides of the 64-link boundary and 32 seeded operator sequences.
The operator digest was `84a156f495d60a0d`.

Three small searches checked ordered evaluation requests, scores,
survivors, child order, lineage through unevaluated crossover products
and archive membership. Every search used eight parents, seed 17 and
three generations with graph edge and node counts as objectives.

| Workload | 022 and 023 trace |
| --- | --- |
| Structural mutation | `4415705720b899c1` |
| Subtree crossover | `7d72ad5830661ba9` |
| Both operators | `41ba923e25a83458` |

### Actual edits in the regression cases

The [counter records](../../benchmarks/023-structural-variation/data/edits.json) agree on every attempt, skipped
pair, rejection, no-op and accepted edit. An accepted pair changes at
least one candidate. A mixed search can mutate a crossover product
before the first evaluation, so counts refer to operator acceptance.

| Workload | Insertions | Deletions | Edge additions | Accepted pairs / attempts | Map conversions 022 → 023 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Structural mutation | 10 | 13 | 6 | 0 / 0 | 35 → 0 |
| Subtree crossover | 0 | 0 | 0 | 10 / 211 | 418 → 0 |
| Both operators | 5 | 11 | 9 | 20 / 22 | 68 → 0 |

In the crossover case, 201 attempts left both candidates unchanged.
Those retries account for substantial work on this small fixture, where
all parents initially differ only at the root. No conclusion about
typical acceptance rates, elapsed time or peak RSS follows from these counts.

### Earlier specifications

- The 71 baseline source hashes matched. The initial local 022 release
  matched the recorded binary. Temporary rebuilds embed different
  absolute source paths. Rebuilt 022 and the new library reproduced
  all 12 archived 022 preflight cases on two and eight CPU workers
  and synchronous and asynchronous Metal. These cases check prior
  behavior with crossover disabled. Both allocation diagnostics in the
  restored checkout reproduced the 022 archive sample for sample.
- Debug, release and parallel workspace checks passed with 279 tests
  and 17 ignored. Metal and search profiling each passed 287 tests in
  debug and release with 17 ignored. Both release example tests passed.
  Formatting, strict Clippy and feature Rustdoc passed. Twenty repetitions
  of 39 seeded checks retained `342a2095835f714d`.
- GOLEM 0.5.0 reproduced the 014 reference, 113 DAG and mutation checks,
  85 earlier checks with 300 warnings, and 30 matching fixed traces.
  Native 014 and batched 015 results matched. The 017 and 018 archived
  audits and live Metal checks passed on the M3 Pro.
- The 147 earlier FEDOT checks passed. Live checks at
  `d1875e7a1ba49c94d13c51d97ec78829bf459ca8` reproduced the fixed
  graphs, branching row alignment and five student folds. Both 60-second
  cutoff tests and cleanup fixtures passed. Sealed 011 and 012 replays
  matched. No holdouts were opened.

[Specification](spec.md) · [Plan](plan.md) · [Tasks](tasks.md) · [Reproduction](quickstart.md)

## Final audit

[PR #10](https://github.com/Lopa10ko/irongolem/pull/10) groups Specs 007–023
with one commit per milestone. Each commit includes its tests and verification record.

The [auditor](../../benchmarks/023-structural-variation/audit.py) reproduced the live CSV and JSON byte for byte
from the compressed streams. The [negative checks](../../benchmarks/023-structural-variation/test_audit.py)
rejected missing and extra rows, changed job metadata, graph and score
digests, altered counts, timing and RSS fields, GPU dispatch changes and a
preflight trace that disagreed with the measured run. All 72 interactive
settings matched the CSV. The archived 019 through 022 reports also
reproduced. See the [build and run manifest](../../benchmarks/023-structural-variation/data/environment.json).

Self-review scored 95/100. The matched builds, separate raw and scored
digests, parent isolation tests and archive replay support the result.
The main limitations are the single machine and bounded graph shapes.
