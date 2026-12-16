# Spec 022 · Allocation reuse results · 2026-12-16

**Peak resident memory fell in all 60 matched searches with 512
individuals and 16–18 nodes.** The median paired reduction was
**4.156 MiB (9.38%)**. Live heap at return fell by 3.042 MiB per pair.
The same searches took a median 5.61% less time than a fresh Spec 021
control. All trajectories, ordered scores, evaluation counts and final
Pareto fronts matched.

[Interactive time, memory and lifetime profiles](../../benchmarks/022-allocation-reuse/profile.html) ·
[Overall and target results](../../benchmarks/022-allocation-reuse/data/overall.json) ·
[72 paired settings](../../benchmarks/022-allocation-reuse/data/summary.csv) · [Reproduction](quickstart.md)

## Large, deep graphs

| Measurement across 60 searches per build | Fresh 021 | Spec 022 |
| --- | ---: | ---: |
| Mean search time, ms | 184.515 | 174.774 |
| Median search time, ms | 182.580 | 173.173 |
| Mean peak RSS, MiB | 43.538 | 39.409 |
| Median peak RSS, MiB | 43.484 | 39.422 |
| Maximum peak RSS, MiB | 47.844 | 43.641 |
| Mean live heap at return, MiB | 21.155 | 18.111 |
| Median live heap at return, MiB | 21.140 | 18.056 |

Each pair uses the same seed, cache state and backend. The [decision
rules](spec.md) use the median of individual differences and time ratios.
The table reports each build's distribution separately. Subtracting the
two medians can give a different answer. Savings in peak RSS ranged from
3.313 to 4.516 MiB. The indexed control ran faster once, by 16.04 ms on
seed 1 with two CPU workers and a partly primed cache. The other 59
searches ran faster with reuse. Median paired time saved was 10.19 ms.

## Complete matrix

| Measurement across 360 searches per build | Fresh 021 | Spec 022 |
| --- | ---: | ---: |
| Mean search time, ms | 59.413 | 56.566 |
| Median search time, ms | 30.645 | 29.119 |
| Sum of timed searches, s | 21.389 | 20.364 |
| Mean peak RSS, MiB | 22.046 | 21.037 |
| Median peak RSS, MiB | 17.492 | 17.375 |
| Mean live heap at return, MiB | 7.420 | 6.570 |
| Median live heap at return, MiB | 4.552 | 4.073 |

Overall median paired speedup was **1.051×**. The new build finished
faster in 341 pairs and slower in 19. It used less heap at return in
all 360 pairs. Peak RSS fell in 284, rose in 71 and tied in five.
The median reduction was 488 KiB. Short graphs at population 32 used
48 KiB more peak RSS at the median. On the deep graphs the reduction
held in all 180 pairs across population sizes.

Each row below covers 60 pairs. Memory changes are 022 minus 021.

| Population | Nodes | Median speedup | Faster pairs | Peak RSS change, KiB | Heap change, KiB |
| ---: | --- | ---: | ---: | ---: | ---: |
| 32 | 6–8 | 1.042× | 47/60 | +48 | −53.53 |
| 32 | 16–18 | 1.061× | 60/60 | −280 | −200.09 |
| 128 | 6–8 | 1.047× | 60/60 | −16 | −211.59 |
| 128 | 16–18 | 1.057× | 59/60 | −992 | −794.34 |
| 512 | 6–8 | 1.041× | 56/60 | −768 | −840.50 |
| 512 | 16–18 | 1.059× | 59/60 | −4,256 | −3,114.78 |

67 of 72 settings met the lower-median and four-of-five win rule.
The five exceptions all used short graphs. At population 32 they were
cold CPU 2, cold synchronous Metal and both partly primed Metal modes.
The fifth was cold synchronous Metal at population 512. The 72 median
paired ratios ranged from 0.985× to 1.092×. When 021 ran first the
median speedup was 1.051×. When 022 ran first it was 1.050×.

## Which allocations survived

A separate diagnostic replayed the same cold, eight-worker seed 1
search with 512 individuals and 16–18 nodes. The [counter](../../benchmarks/022-allocation-reuse/allocations.rs)
records requests in seven selected scopes. These figures exclude
untracked allocations, the counter's tag and allocator overhead. They
describe a single deterministic replay. The timed releases use normal
allocation. Both [original](../../benchmarks/022-allocation-reuse/data/allocations-baseline.json) and
[optimized](../../benchmarks/022-allocation-reuse/data/allocations-reuse.json) diagnostic samples reproduced
exactly in a second build.

| Scope | 021 requests | 022 requests | Requested MiB, 021 → 022 | Live MiB at return, 021 → 022 |
| --- | ---: | ---: | ---: | ---: |
| Initial population and optimizer | 257,951 | 207,781 | 13.899 → 10.950 | 2.742 → 2.105 |
| Mutation index | 24,576 | 120 | 4.426 → 0.016 | 0 → 0 |
| Exchange choice | 18,432 | 15,360 | 1.080 → 0.689 | 0.200 → 0.200 |
| Private nodes | 156,168 | 156,168 | 9.912 → 9.912 | 3.109 → 3.109 |
| Links and output order | 102,275 | 54,104 | 3.946 → 1.243 | 0.135 → 0.135 |
| Restoring graphs for evaluation | 137,812 | 10,752 | 10.270 → 1.673 | 2.700 → 0.738 |
| Recording history | 65,845 | 65,845 | 4.677 → 4.677 | 3.265 → 3.265 |
| **Total tracked** | **763,059** | **510,130** | **48.210 → 29.161** | **12.151 → 9.552** |

The initial profile showed two distinct lifetimes. Index allocations
already fell to zero between generations. Restored graph storage grew
as history accumulated. That finding drove two changes.

1. [Mutation](../../crates/irongolem/src/golem/optimisers/genetic/operators/mutation.rs)
   reuses the [index buffers](../../crates/irongolem/src/golem/dag/linked_graph/indexed.rs)
   for each population call and retries. They hold integer indices and
   traversal state. Every attempt rebuilds the mapping from live links.
   The buffer that marks children becomes the shuffled candidate list
   after finding the root. Mutable nodes remain private to each candidate.
2. [Linked graphs](../../crates/irongolem/src/golem/dag/linked_graph.rs)
   can now build their [child lookup](../../crates/irongolem/src/golem/dag/linked_graph/children.rs)
   as one contiguous list of reverse edges. Stable grouping preserves
   registration order, including displaced children. Construction walks
   roots iteratively in the existing order. A structural edit converts
   the packed list to an editable map on demand. Direct link edits still
   participate in child and root lookups.

Across the tracked scopes, requests fell 33.15% and cumulative requested
bytes fell 39.51%. Requests up to 32 bytes fell from 419,888 to 213,972.
At return the tracked reduction was 2.599 MiB. Most came from restoring
graphs and initial construction. Dropping the returned front and history
left 2.805 MiB in 021 and 2.143 MiB in 022. Dropping the optimizer freed
all remaining tracked bytes in both builds. Full history was retained
throughout each search. These counters do not measure total process RSS.

## Time and backend choice

With 512 individuals, 16–18 nodes, a cold cache and eight CPU workers,
median elapsed time fell from 191.423 to 181.357 ms. Host evaluation
work fell from 19.435 to 14.744 ms, initial construction from 19.579
to 17.244 ms, and mutation construction from 53.732 to 51.892 ms.
These stage medians give context. The experiment measures the two
optimizations together and cannot isolate their individual speedups.

Median paired speedup against each backend's own control was 1.051× on
two CPU workers, 1.054× on eight, 1.045× on synchronous Metal and 1.047×
on asynchronous Metal. **CPU remains the default.** Each release met
the [GPU criterion](../019-search-profile/spec.md) in one of 12 settings
with actual submissions. With 512 individuals, deep graphs and partial
priming, asynchronous Metal took 166.082 ms versus 166.633 ms for eight
workers. It won four of five pairs against eight workers and all five
against two. Cold, it won only one pair against eight workers.
Fully primed searches did no device work.

## Verification and handoff

The maintainer selected the 021 control, the allocation work and the full
paired rerun. The main session ran `022-m3-pro` on macOS 26.6.2 with
Rust 1.85, an M3 Pro with 12 CPU cores and 18 GPU cores, and 18 GiB of RAM.
The local tree on `48c83b4` already contained earlier milestones.
The [manifest](../../benchmarks/022-allocation-reuse/data/environment.json) and [patch](../../benchmarks/022-allocation-reuse/data/reuse.patch)
pin the sources. The control matched the 70 recorded source hashes and
the final 021 binary SHA-256. The [builder](../../benchmarks/020-graph-equality/build.py)
reconstructed the 022 pair, the 021 pair and all four 020 releases in
temporary copies. All eight builds passed the six CPU preflight traces.

- [Graph tests](../../irongolem-tests/tests/unit/dag/graph_comparison.rs)
  compare bulk and incremental construction across 1,024 topologies and
  check direct edits, repeated edges, replacement and reconnection.
  The original control showed that reconnection restores the indexed
  child's original position. The regression test records that behavior.
  [Mutation tests](../../irongolem-tests/tests/unit/optimizers/gp_operators/mutation/indexed.rs)
  compare mixed batches with separate calls across retries and fallback
  inputs. A weak-reference test checks that scratch retains capacity
  without keeping graph nodes alive.
- Debug and release passed 272 default workspace tests and 280 each
  with Metal and profiling. Parallel default and two release search
  example tests passed. The existing 17 ignored tests and three warnings
  in the test crate remain. Formatting, strict Clippy and Rustdoc passed.
  Twenty processes each passed 39 checks with digest `342a2095835f714d`.
  Native search ran. The 014 and 015 outputs agreed. Archived 017 and 018
  audits and live Metal checks passed.
- GOLEM 0.5.0 reproduced the 014 fixture and passed 113 DAG and mutation
  checks and 85 earlier tests with 300 warnings. All 30 fixed traces
  matched. The 147 earlier FEDOT tests passed. Live checks at
  `d1875e7a1ba49c94d13c51d97ec78829bf459ca8` reproduced fixed graphs,
  branching alignment and five student folds. Both 60-second cutoffs,
  cleanup fixtures and sealed 011 and 012 cache replays passed. The
  holdouts remained sealed.
- The [runner](../../benchmarks/022-allocation-reuse/run.py) passed 24 live preflight searches before 864 matrix
  searches. The only exclusions from timed summaries were preflight and
  144 warm-ups. Each release ran first 180 times. Per measured release,
  564,480 requests comprised 242,268 submissions and 322,212 cache hits.
  There were zero failures and zero inherited evaluations. Metal data
  buffers peaked at 320 KiB within the 1 MiB cap.
- The [audit](../../benchmarks/022-allocation-reuse/audit.py) reproduced the live CSV and JSON from the
  archived streams byte for byte. It rejected nine altered copies with
  missing rows or incorrect job, order, trajectory, score, peak RSS,
  elapsed time, submission or dispatch fields. All 72 interactive
  selections matched the CSV. The report was rendered in Chrome.

Self-review scored 95/100 after checking child order on reconnection,
buffer lifetime and reproducibility. Both decision rules passed. The
evidence covers one Mac, arithmetic graphs, the default verifier and
single-operation mutation with zero crossover probability. The first
structural edit now pays for materializing the map. Edit-heavy workloads
and FEDOT model fitting have no new timing evidence here.

## Recommendation

Measure active crossover and structural mutations next. Compare the
frequency and cost of converting packed child lists to editable maps.
Use the same seeded edits for both builds and check parent isolation,
ordered descendants, full lineage and quality before timing. The current
results are ready for maintainer review.
