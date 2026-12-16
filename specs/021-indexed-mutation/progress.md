# Spec 021 · Indexed mutation results · 2026-12-15

**The median paired speedup over a fresh Spec 020 build was 1.524×.**
The indexed build used 34.37% less time per matched search at the median.
It finished faster in all 360 measured pairs and preserved scores, search
histories, Pareto fronts and evaluation counts. Peak resident memory rose
by a median **48 KiB per pair**. The live heap fell by 3.91 KiB per pair.

[Interactive results](../../benchmarks/021-indexed-mutation/profile.html) · [Per-setting CSV](../../benchmarks/021-indexed-mutation/data/summary.csv)
· [Overall results](../../benchmarks/021-indexed-mutation/data/overall.json) · [Reproduction](quickstart.md)

## Complete searches

| Metric across 360 measured searches per build | Fresh 020 | Indexed 021 |
| --- | ---: | ---: |
| Mean search time, ms | 88.540 | 59.349 |
| Median search time, ms | 48.664 | 30.672 |
| Sum of search timers, s | 31.874 | 21.365 |
| Mean peak RSS, MiB | 21.951 | 22.048 |
| Median peak RSS, MiB | 17.516 | 17.508 |
| Maximum peak RSS, MiB | 47.172 | 48.047 |
| Mean live heap at completion, MiB | 7.426 | 7.420 |
| Median live heap at completion, MiB | 4.553 | 4.551 |

The [protocol](spec.md) pairs each seed, workload and backend before
computing a ratio or difference. Sorting both sets of observations
independently changes which runs supply the two middle values. This
explains why the median peak RSS in the table falls slightly even though
the typical matched pair used more memory. Peak RSS increased in 219
pairs, decreased in 131 and tied in ten. Live heap decreased in 315 pairs.

All 72 combinations met the lower-median and four-of-five win criterion.
Median speedups ranged from 1.217× for cold, short graphs at population
32 on asynchronous Metal to 1.750× for fully primed, deep graphs at
population 32 on eight CPU workers. Each row below combines 60 pairs
across cache states and backends. Positive memory changes mean 021 used
more. The speedup is 020 elapsed time divided by 021 elapsed time.

| Population | Nodes | Median paired speedup | Peak RSS change, KiB | Heap change, KiB |
| ---: | --- | ---: | ---: | ---: |
| 32 | 6–8 | 1.515× | −40 | −0.88 |
| 32 | 16–18 | 1.625× | +56 | −1.02 |
| 128 | 6–8 | 1.498× | −24 | −3.50 |
| 128 | 16–18 | 1.624× | +160 | −4.13 |
| 512 | 6–8 | 1.421× | −80 | −14.02 |
| 512 | 16–18 | 1.518× | +600 | −15.47 |

The longer graphs show a consistent tradeoff across population sizes.
For 512 individuals and 16–18 nodes, the live heap difference fell to
just 16 bytes after the optimizer and cache were released, while current
RSS remained 624 KiB higher at the median. This exploratory check uses
the saved `memory.empty` snapshots. Allocation patterns and retained
pages could explain the gap. These counters cannot identify its cause.

## Where the time went

The same arithmetic search with 512 individuals, 16–18 nodes, eight CPU
workers and a cold cache took a mean 287.428 ms in 020 and 192.712 ms
in 021. The table shows five-seed medians. Offspring includes candidate
construction and the subsequent comparison. Stage medians do not sum.

| Stage, ms | Fresh 020 | Indexed 021 |
| --- | ---: | ---: |
| Complete search | 286.595 | 191.969 |
| Offspring | 179.406 | 84.422 |
| Candidate construction, exchange and verification | 148.667 | 53.840 |
| Post-mutation comparison | 23.328 | 23.508 |
| Evaluation including host work | 37.501 | 37.606 |
| Survivor selection | 31.960 | 32.048 |
| Archive | 15.620 | 15.611 |

Across all 360 pairs the combined construction, exchange and verification
stage had a 2.749× median speedup. In 021, index construction checks the
DAG rules and private materialization connects the replacement directly.
The separate verifier timer is therefore zero for these searches. The
combined metric includes both tasks. This comparison measures the entire
change together and cannot isolate a speedup from storage alone.

## What changed in Rust

- [Indexed storage](../../crates/irongolem/src/golem/dag/linked_graph/indexed.rs)
  uses a flat array of parent indices, offsets and child counts for one
  attempt. A traversal detects cycles and checks full reachability from one
  root. It also prepares the root-first order used after replacement.
  The representation borrows the active node list and uses O(V + E)
  temporary space. It keeps no state between attempts.
- [Mutation](../../crates/irongolem/src/golem/optimisers/genetic/operators/mutation.rs)
  chooses an exchange with the [existing shuffle and node factory](../../crates/irongolem/src/golem/optimisers/genetic/operators/base_mutations.rs)
  before constructing the private result. The indexed path removes the
  intermediate recursive graph clone, rewiring and re-sort. The returned
  graph still needs independently mutable nodes and fresh UIDs. It skips
  copying a replaced primary's content. When a replaced node has parents,
  020 also exposes the displaced node through child lookup. The private
  copy retains this behavior and the original child order.
- The [built-in verifier](../../crates/irongolem/src/golem/optimisers/genetic/params.rs)
  has a shared stateless instance. Only that exact verifier can use the
  proof from the index. Acyclicity excludes self-loops and full reachability
  from one root guarantees connectivity, including the valid singleton.
  The replacement uses the same links. A custom verifier always runs
  on a private candidate, including when no exchange is available.
  Equality is checked after any callback edits.
- Multiple roots, cycles, empty graphs, duplicate parent edges or external
  parent references use the linked path before any exchange draws.
  Other mutation types retain their existing implementations. No public
  graph storage migration or glossary changes were made.

## CPU and Metal

The median paired speedups were 1.514× on two CPU workers, 1.556× on eight,
1.498× on synchronous Metal and 1.503× on asynchronous Metal. Across
backends, the median speedup was 1.438× cold, 1.521× partly primed and
1.572× fully primed. Fully primed searches made no device calls.

**CPU stays the default.** Each build met the [019 GPU criterion](../019-search-profile/spec.md)
in one of twelve settings with submissions. At 512 individuals, 16–18
nodes and 59.36% cache hits, asynchronous Metal won all five pairs against
both CPU pools. Its 021 median was 175.164 ms versus 177.078 ms for eight
workers, 186.716 ms for two and 183.995 ms for synchronous Metal. With a
cold cache on the same graphs, eight workers finished in 191.969 ms versus
192.572 ms for asynchronous Metal. The latter won three of five pairs.

## Verification and handoff

The maintainer chose mutation-only scope and the two-build rerun. The main
session ran `021-m3-pro` on macOS 26.6.2 with Rust 1.85.0, an Apple M3 Pro,
12 CPU cores, 18 GPU cores and 18 GiB of RAM. The local tree on `48c83b4`
already contained earlier milestones. The [manifest](../../benchmarks/021-indexed-mutation/data/environment.json)
pins the build inputs, runner and observations. The control matched all
69 recorded sources and the final 020 binary digest. The extended
[builder](../../benchmarks/020-graph-equality/build.py) reconstructed the two releases
and all four original 020 variants in temporary copies. Each rebuilt
variant reproduced the six CPU preflight traces.

- The [tests](../../irongolem-tests/tests/unit/optimizers/gp_operators/mutation/indexed.rs)
  include 320 linked comparisons with seeded factory state, retained
  rejected candidates, verifier edits, isolation of sibling mutations and
  all 1,024 edge subsets of a topologically ordered five-node graph.
  Unit tests directly exercise a shared primary and unsupported inputs.
- Both releases passed 24 hardware preflight searches in total. The
  [runner](../../benchmarks/021-indexed-mutation/run.py) then ran 864 fresh processes, including 144 warm-ups.
  Each build ran first in 180 measured pairs. The median ratios were
  1.523× when the control ran first and 1.524× when 021 ran first.
  Every release completed 564,480 measured requests, 242,268 submissions,
  322,212 cache hits and zero failed or inherited evaluations. Maximum
  explicit Metal data buffers reached 320 KiB within the shared 1 MiB cap.
- The [audit](../../benchmarks/021-indexed-mutation/audit.py) verified ordered score and trajectory digests,
  final quality, histories, stage partitions, dispatches and memory against
  the saved 020 runs and 019 rules. All observations were kept. The
  compressed archives and live streams produced identical CSV and JSON.
  Nine corrupted copies failed checks for missing rows, job number, order,
  trajectory, scores, peak RSS, elapsed time, submissions or dispatches.
  All 72 interactive selections matched the CSV.
- Debug and release each passed 268 default workspace tests, 276 with
  Metal and 276 with profiling. The parallel default run and two profile
  example tests passed. The existing 17 ignored tests and three test-crate
  warnings remain. Formatting, strict Clippy and Rustdoc passed. Twenty
  fresh test processes each passed 39 checks with ordered trace
  `342a2095835f714d`. Native search ran, 014 and 015 outputs agreed,
  and 017 and 018 archived audits and live Metal checks passed.
- The pinned GOLEM 0.5.0 reference passed 79 mutation and reproducibility
  tests, 34 DAG tests and 85 earlier checks with 300 warnings. Its 014
  fixture and all 30 fixed traces matched. All 147 FEDOT tests passed
  after correcting the archive paths for the data fixtures. Live fixed
  graphs, DAG alignment and five student folds matched at FEDOT
  `d1875e7a1ba49c94d13c51d97ec78829bf459ca8`. Both 60-second cutoffs,
  cleanup fixtures and sealed 011 and 012 cache replays passed. The
  holdouts stayed sealed.

These timings cover single-operation mutation with the default verifier,
zero crossover probability and arithmetic graphs on one Mac. The experiment
does not measure custom verifier speed, active crossover or FEDOT fitting.
Self-review scored 95/100 after checking child order, adding independent
exchange draws to the test oracle and testing the verifier proof. The
implementation and evidence are ready for maintainer review.

## Next step

Profile allocation sizes and lifetimes before changing storage further.
At 512 individuals and 16–18 nodes, separate temporary index buffers,
returned linked nodes, child lists and history retention. Test reuse of
scratch vectors across attempts with the same isolation checks. Retain
the 021 control and compare both time and peak RSS. The current evidence
supports faster searches and leaves peak memory as an open problem.
