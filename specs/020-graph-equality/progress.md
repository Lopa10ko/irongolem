# Spec 020 · Native graph equality results · 2026-12-15

**The final Rust build finished faster in all 360 measured pairs.** Its
median paired speedup over the fresh Spec 019 baseline was **1.489×**,
or **32.9% less search time**. The ordered scores, survivors, lineage,
Pareto archives and evaluation counts matched the original 019 runs.
Median peak resident memory stayed at 17.51 MiB.

[Interactive comparison](../../benchmarks/020-graph-equality/profile.html) · [288 rows of results](../../benchmarks/020-graph-equality/data/summary.csv)
· [Reproduction and audit](quickstart.md) · [Protocol](spec.md)

## What each change saved

The four releases are cumulative. Each row below compares the new build
with its predecessor, except the last row, which compares the final build
with the fresh baseline. Each pair uses the same workload, backend and seed.

| Change | Median paired speedup | Median time saved | Faster pairs | Consistent settings |
| --- | ---: | ---: | ---: | ---: |
| Structural equality and root lookup | 1.369× | 11.000 ms | 359/360 | 72/72 |
| Add mutation changes | 1.027× | 1.110 ms | 319/360 | 61/72 |
| Add crossover changes | 1.052× | 2.351 ms | 344/360 | 70/72 |
| Final vs fresh 019 | **1.489×** | **13.563 ms** | **360/360** | **72/72** |

Speedup is the median of 360 individual time ratios. A consistent setting
requires a lower median and at least four wins in five seeds. The smaller
mutation improvement varied most, with 41 pairs that did not improve.
Each step measures the change with earlier changes already present.
Multiplying the medians would give an incorrect overall estimate.

| Build | Mean ms | Median ms | Total s | Median peak RSS MiB | Max peak RSS MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fresh 019 | 138.248 | 72.043 | 49.769 | 17.508 | 47.375 |
| Equality | 95.940 | 51.187 | 34.539 | 17.531 | 47.438 |
| + Mutation | 93.388 | 50.162 | 33.620 | 17.461 | 47.703 |
| + Crossover | 88.963 | 48.654 | 32.027 | 17.508 | 47.344 |

These are raw times across 360 measured searches per build. Summing
the timers gives a 1.554× speedup because longer searches carry more
weight. Process peaks include setup and cache priming. The largest
explicit Metal buffer allocation across a search was 320 KiB within
the shared 1 MiB limit.

## Where the improvement was largest

Deeper graphs benefited most. Each row covers 60 pairs across all cache
states and backends. The first three columns of speedups are incremental.

| Population | Nodes | Equality | + Mutation | + Crossover | Final vs 019 |
| ---: | --- | ---: | ---: | ---: | ---: |
| 32 | 6–8 | 1.301× | 1.020× | 1.048× | 1.406× |
| 32 | 16–18 | 1.521× | 1.027× | 1.064× | 1.658× |
| 128 | 6–8 | 1.294× | 1.028× | 1.043× | 1.390× |
| 128 | 16–18 | 1.525× | 1.032× | 1.061× | 1.664× |
| 512 | 6–8 | 1.258× | 1.028× | 1.040× | 1.346× |
| 512 | 16–18 | 1.540× | 1.027× | 1.055× | 1.666× |

For 512 individuals, 16–18 nodes, a cold cache and eight CPU workers,
the median fell from **473.754 to 288.494 ms**. The means were 474.815
and 290.708 ms. The breakdown below uses the medians of five seeds.
Offspring time includes cloning, operation changes, verification,
post-mutation comparison and crossover. These counters overlap with
their enclosing stages and should not be added to them.

| Time in ms | Fresh 019 | Equality | + Mutation | + Crossover |
| --- | ---: | ---: | ---: | ---: |
| Complete search | 473.754 | 312.909 | 305.946 | 288.494 |
| Offspring | 331.287 | 204.031 | 196.255 | 181.631 |
| Graph cloning | 55.912 | 55.576 | 55.198 | 55.488 |
| Operation change | 63.101 | 42.554 | 42.599 | 42.315 |
| Verification | 52.474 | 52.609 | 52.534 | 52.540 |
| Post-mutation comparison | 102.098 | 30.656 | 23.768 | 23.834 |
| Crossover path | 52.672 | 17.152 | 17.318 | 2.930 |
| Archive | 49.096 | 15.759 | 15.831 | 15.538 |
| Survivor selection | 32.102 | 32.345 | 32.175 | 32.258 |
| Backend calls | 17.973 | 18.127 | 18.219 | 17.947 |

The [first change](../../crates/irongolem/src/golem/dag/equality.rs)
assigns a local ID to each distinct node label and sorted list of parent
IDs. It compares complete keys, visits each shared ancestor once per
graph and discards all IDs after the comparison. Repeated parents still
count. Duplicate outputs collapse into a set. The same build also
[finds roots](../../crates/irongolem/src/golem/dag/linked_graph.rs)
by scanning live links and checking remaining indexed children. Other
operations use root lookup too, so this step measures both changes together.

[Mutation](../../crates/irongolem/src/golem/optimisers/genetic/operators/mutation.rs)
checks the verified candidate and can stop at the first differing label
along a single-parent path. It avoids copying the parent individual and
comparing it with itself when every attempt fails.
[Crossover](../../crates/irongolem/src/golem/optimisers/genetic/operators/crossover.rs)
uses the same comparison and keeps skipped pairs in the input vector.
**The 019 workload sets crossover probability to zero.** These savings
cover the decision to skip a pair. Active crossover and retry behavior
have regression tests but no timing claim here.

## CPU and Metal

The median final speedups over each backend's own baseline were 1.530×
for two CPU workers, 1.543× for eight, 1.450× for synchronous Metal and
1.472× for asynchronous Metal. The changes help all four because the
optimizer generates and compares graphs on the host.

**Keep CPU as the default.** In the final build, only one of 12 settings
with actual submissions met the [019 GPU criterion](../019-search-profile/spec.md).
With 512 individuals, 16–18 nodes and 59.36% cache hits, asynchronous
Metal won all five pairs against both CPU pools. Its median of 272.326 ms
was just 0.73% below eight workers at 274.329 ms. Two workers took
284.878 ms and synchronous Metal took 282.245 ms. With a cold cache,
asynchronous Metal took 291.905 ms versus 288.494 ms for eight workers,
winning two pairs. The six fully primed settings made no device calls.
Five seeds on one Mac give limited evidence for a small backend difference.

## Workload and audit

The maintainer selected four interleaved builds. The main session ran
`020-m3-pro` on an Apple M3 Pro with 12 CPU cores, 18 GPU cores and
18 GiB of memory, macOS 26.6.2 and Rust 1.85.0. The working tree on
`48c83b4` already contained earlier local milestones. The fresh control
executable matched the original 019 SHA-256. The [manifest](../../benchmarks/020-graph-equality/data/environment.json)
and [patches](../../benchmarks/020-graph-equality/data/changes/) identify the exact sources. Rebuilding in
a temporary directory reproduced all four source states and a CPU
smoke test matched for each.

- The [runner](../../benchmarks/020-graph-equality/run.py) completed 48 separate hardware preflight searches
  before the **1,728** matrix searches. Each build had 18 settings,
  four backends, one warm-up and five measured seeds per combination.
  The 288 warm-ups are excluded from timing summaries. Each release
  occupied each of the four positions 90 times in the measured runs.
- Each fresh process ran six generations of the [019 optimizer](../019-search-profile/quickstart.md)
  over branching arithmetic graphs, with steady-state SPEA2 selection,
  16,384 samples, batches up to 128 and 16 Metal threadgroups per graph.
  Caches were empty or primed by a three- or six-generation restart.
  The timer covers construction through the returned archive. Device
  setup, priming and post-search validation fall outside the timer.
- Across 1,440 measured searches the [audit](../../benchmarks/020-graph-equality/audit.py) reconciled
  2,257,920 requests, 969,072 submissions and 1,288,848 cache hits.
  Zero evaluations failed or were inherited. Every observation matched
  the 019 score and trajectory checks, including the final front.
  All observations are preserved in [four streams per phase](../../benchmarks/020-graph-equality/data/).
  The live and archived summaries matched byte for byte. Seven damaged
  copies failed checks for missing rows, job number, build order, score
  digest, history, peak RSS or elapsed time. All 72 interactive selections
  matched the CSV.

## Compatibility and regression checks

- The [DAG tests](../../irongolem-tests/tests/unit/dag/graph_comparison.rs)
  matched the old root and description rule on 8,256 pairs of generated
  graphs. Additional cases cover stale child indexes, live edits, aliases,
  repeated parents, shared branches, labels and cycles. The iterative
  comparison handled a 4,097-node chain and a 64-layer DAG with two
  references per layer in 65 distinct classes.
- Public descriptions and ordered evaluation keys are unchanged. Labels
  with unescaped parentheses or semicolons, including some rendered
  parameters, can be ambiguous. Such graphs, distinct nodes with the
  same UID and reachable cycles retain the old recursive comparison cost
  when the shortcut cannot decide. A rootless graph still compares equal
  to an empty graph. The [spec](spec.md) records how Rust differs from
  GOLEM 0.5.0. The operator tests preserve the Rust draw order, including
  equal parents and the inclusive probability boundary.
- Debug and release each passed 262 default workspace tests, 270 with
  Metal and 270 with profiling. The two release example tests passed.
  The existing 17 ignored tests and three test-crate warnings remain.
  Formatting, strict Clippy and Rustdoc passed. Twenty fresh processes
  each passed 24 focused tests with ordered digest `342a2095835f714d`.
  Live 017 and 018 Metal verification passed in the ordinary Metal build.
- GOLEM 0.5.0 passed 85 reference tests with 300 warnings and 34 targeted
  tests. Its 014 fixture matched byte for byte, the 014 and 015 examples
  agreed, and all 30 fixed traces matched.
- All 147 earlier FEDOT tests passed. Live checks at
  `d1875e7a1ba49c94d13c51d97ec78829bf459ca8` reproduced fixed graphs,
  branching row alignment and five student folds. Both 60-second cutoffs,
  cleanup fixtures and the 011 and 012 cache replays passed. The holdouts
  remained sealed. This experiment measures Rust search overhead on
  arithmetic graphs. FEDOT model training was outside the timed workload.

## Recommendation for Spec 021

Start with copying during single-operation mutation. Across the 30 cold
eight-worker runs, the median share of elapsed time was 63.0% for
offspring, including 18.3% for cloning, 17.3% for verification and 16.0%
for changing the operation. Backend calls took 8.1%. Test a private
indexed representation for editing a candidate while preserving parent
isolation, graph ordering, custom verifier edits and no-op detection.
Replay the same trajectories before comparing time and memory.

Self-review scored 95/100 after adding stale-index and active crossover
retry coverage. The remaining limits are the recursive fallback, the
single machine and the lack of timing evidence for active crossover.
Implementation and verification are complete. Interpretation awaits
maintainer review.
