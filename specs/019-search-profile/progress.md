# Spec 019 · Complete search results · 2026-12-15

**Keep CPU evaluation as the default.** Neither Metal mode consistently
beat both CPU pools in any of the 12 settings with uncached work. The
six fully primed settings needed no device calls. Asynchronous Metal did
beat synchronous Metal by the [declared criterion](spec.md) in all four
settings with 512 individuals and actual submissions.

The largest opportunity is in generating offspring. Across the 30 cold
eight-worker searches, the median share for offspring was **70.8%** of
elapsed time. Backend calls took **5.6%**. The first proposed change is
to reduce the cost of checking graph equality. No search policy, graph
operator behavior or GPU kernel was changed in this milestone.

[Interactive profile](../../benchmarks/019-search-profile/profile.html) · [All means, medians and ranges](../../benchmarks/019-search-profile/data/summary.csv)
· [Raw runs](../../benchmarks/019-search-profile/data/matrix.jsonl) · [Reproduction](quickstart.md)

## Why the median and paired results differ

For 512 individuals with 16–18 nodes and a cold cache, asynchronous Metal
looked faster by the two medians. On matching seeds, eight CPU workers
finished first three times. The median paired difference was **3.44 ms
slower** for asynchronous Metal. The mean differed by 0.08 ms. With only
five seeds and a 4/5 paired-win threshold, this does not establish a GPU
advantage. The table shows milliseconds for a complete search.

| Backend | Mean | Median | Min–max | Median peak RSS, MiB | Max Metal buffers, KiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| CPU 2 | 495.63 | 494.64 | 484.2–514.6 | 38.52 | — |
| CPU 8 | 482.11 | 475.93 | 459.8–527.4 | 38.81 | — |
| Synchronous Metal | 487.91 | 488.55 | 477.0–503.9 | 45.56 | 160 |
| Asynchronous Metal | 482.19 | 463.77 | 458.6–534.8 | 45.88 | 320 |

| Seed | CPU 8, ms | Async, ms | Faster backend |
| --- | ---: | ---: | --- |
| 1 | 475.93 | 463.77 | Async |
| 2 | 485.60 | 490.50 | CPU 8 |
| 3 | 527.41 | 534.83 | CPU 8 |
| 4 | 459.75 | 463.19 | CPU 8 |
| 5 | 461.89 | 458.63 | Async |

On the same workload async beat synchronous Metal on four seeds and
saved a median paired 17.06 ms. The two-slot path can help a caller
who already uses Metal. The decision to switch from CPU is separate.

## All settings

Each time below is the median of five measured searches in milliseconds.
Hits are the observed mean percentages over matched seeds. The three
rows per graph size are cold, partly primed and fully primed in that
order. A dash marks a run with no GPU work.

| Population | Nodes | Hits | CPU 2 | CPU 8 | Sync Metal | Async Metal | Async wins vs CPU 8 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 32 | 6–8 | 0.0% | 11.13 | 10.94 | 16.70 | 16.85 | 0/5 |
| 32 | 6–8 | 66.1% | 9.56 | 9.59 | 10.76 | 10.91 | 0/5 |
| 32 | 6–8 | 100.0% | 8.99 | 8.80 | 9.03 | 8.81 | — |
| 32 | 16–18 | 0.0% | 25.86 | 24.67 | 30.89 | 31.68 | 0/5 |
| 32 | 16–18 | 58.5% | 24.33 | 23.91 | 26.22 | 25.54 | 0/5 |
| 32 | 16–18 | 100.0% | 23.18 | 23.85 | 23.53 | 23.05 | — |
| 128 | 6–8 | 0.0% | 44.14 | 40.19 | 48.28 | 48.25 | 0/5 |
| 128 | 6–8 | 72.8% | 39.68 | 38.79 | 41.19 | 40.26 | 0/5 |
| 128 | 6–8 | 100.0% | 38.11 | 37.27 | 38.56 | 36.79 | — |
| 128 | 16–18 | 0.0% | 107.72 | 101.73 | 109.38 | 108.32 | 0/5 |
| 128 | 16–18 | 59.5% | 101.74 | 98.37 | 100.92 | 100.04 | 0/5 |
| 128 | 16–18 | 100.0% | 97.32 | 97.41 | 97.80 | 97.63 | — |
| 512 | 6–8 | 0.0% | 191.12 | 179.22 | 198.65 | 187.27 | 0/5 |
| 512 | 6–8 | 86.8% | 172.03 | 169.36 | 173.52 | 171.82 | 1/5 |
| 512 | 6–8 | 100.0% | 170.66 | 169.45 | 169.05 | 170.20 | — |
| 512 | 16–18 | 0.0% | 494.64 | 475.93 | 488.55 | 463.77 | 2/5 |
| 512 | 16–18 | 59.4% | 463.68 | 462.28 | 462.21 | 455.32 | 2/5 |
| 512 | 16–18 | 100.0% | 451.32 | 457.06 | 452.50 | 449.77 | — |

In [018](../018-async-evaluation/progress.md) eight ready batches could
run consecutively. Evolution introduces a barrier at every population.
With a limit of 128 requests, populations of 32 and 128 had no adjacent
batches to overlap. A cold population of 512 yielded four batches at
each of seven evaluation points, or 21 adjacent pairs per search. Partial
priming reduced that to three pairs for the short graphs and nine for
the deep graphs. The short partial case showed actual preparation overlap
on only one of its five seeds. Its wall-time difference cannot be
attributed solely to overlap.

The [fixture](../../benchmarks/search_profile/apple/fixture.rs)
uses a shared input, two arms, an ordered binary merge and a tail. Both
size bands vary by two nodes so complexity remains a search objective.
The arithmetic operations stay integral on a repeating five-value input.
With at most 18 nodes, one binary operation and a target of 2x²+1, the
absolute residual stays at most 31. The largest possible sum of squared
residuals is below 2²⁴ for 16,384 samples. This permits an exact f32
score comparison across reduction orders. This workload deliberately
differs from 018's continuous input grid and operation set.

Each run used a full initial population, six generations, single-operation
mutation with probability one, crossover probability zero, steady-state
SPEA2 selection, full history and the same two metrics. No trials were
dropped. The 30 independent cold CPU 8 trajectories improved the best
initial loss on 13 occasions. Score sequences, graph order, parent links,
archive order and final quality matched across the four backends and all
three cache conditions. These results concern arithmetic graph search on
this Mac. They do not predict model fitting or AutoML quality.

## What took time

The [timers](../../crates/irongolem/src/golem/optimisers/profile.rs)
compile under `search-profile`. Each observation begins with graph
and optimizer creation and ends when the optimizer returns the archive.
The solver's final history entry is included. Dataset and backend setup,
priming, memory snapshots, post-run signature verification and output are
separate. Instrumentation and an ordered score digest add work to all
arms. This is a comparison of profiled builds.

| Stage, cold 512, 16–18 nodes | CPU 8 median ms | Async median ms |
| --- | ---: | ---: |
| Initial graphs and optimizer | 19.18 | 19.03 |
| Offspring generation | 329.12 | 329.27 |
| Evaluation outside backend calls | 19.23 | 19.05 |
| Backend calls including waiting | 17.86 | 18.74 |
| Survivor selection | 31.96 | 31.81 |
| Archive update and generation accounting | 48.91 | 47.90 |
| History and population recording | 1.99 | 2.02 |

At this size, the median CPU 8 time inside backend calls was already
slightly lower than with asynchronous Metal. Median backend setup took
0.11 ms on CPU 8 and 8.87 ms on asynchronous Metal. Setup plus search
had medians of 476.05 and 472.65 ms respectively. The paired test uses
the predeclared search timer. Medians of component times need not sum
to the median total.

## What retained memory

Peak RSS is the process high-water mark through search completion.
Every observation used a new process. Priming and initialization can
raise the peak before the clock starts. The [memory reader](../../benchmarks/search_profile/apple/memory.rs)
also sampled live heap bytes across macOS malloc zones. The following
are medians for the largest cold case.

| Boundary | CPU 8 heap, MiB | Async heap, MiB |
| --- | ---: | ---: |
| Before search | 0.27 | 0.74 |
| Search returned, optimizer and cache alive | 20.60 | 21.48 |
| Optimizer, front and GPU data buffers released | 5.66 | 6.55 |
| Cache also released | 0.28 | 1.16 |

Across all measured cases the largest RSS was 47.52 MiB. The maximum
explicit Metal data was 320 KiB within a 1 MiB cap. Heap, device buffers
and process RSS have different accounting boundaries on unified memory.
Do not add them together. The retained-heap drop after releasing the
optimizer covers multiple structures, including graph state and history.
These snapshots cannot assign the entire drop to one structure.

Full priming on the same deep CPU 8 case moved the median measured restart
from 475.93 ms to 457.06 ms, after a median 476.90 ms prior search.
The saved work is useful when that prior run already exists. The cache
test uses the same deterministic seed, so its 100% hit rate is a ceiling.
The partial case replays a three-generation search with its initial
population. Overlap with later graphs raised hit rates above 4/7.

## Ranked follow-up work

1. **Reduce graph equality costs.** In the large deep cold CPU 8 case,
   the [post-mutation comparison](../../crates/irongolem/src/golem/optimisers/genetic/operators/mutation.rs)
   took a median 101.78 ms. The
   [comparison](../../crates/irongolem/src/golem/dag/linked_graph.rs)
   builds sets of [recursive descriptions](../../crates/irongolem/src/golem/dag/graph_node.rs)
   with cloned visit paths and sorted parent strings. Test early rejection
   on unequal structural summaries and reuse shared ancestor work within
   a comparison. Retain the current exact comparison for possible ties.
   Preserve cycles, shared nodes, multiple outputs and the existing
   parent-order rules. Keep the ordered evaluation cache key separate.
2. **Reduce graph copying and rebuilding for a single change.** Deep
   cloning took 55.25 ms and [changing the operation](../../crates/irongolem/src/golem/optimisers/genetic/operators/base_mutations.rs)
   took another 62.91 ms. Test a private indexed copy that updates one
   operation without rebuilding unchanged links. Verification took
   52.48 ms. Profile which validation passes can safely reuse topology
   checks for arity-preserving edits. Retain the custom verifier contract,
   parent isolation and stable ordering. These costs are upper bounds
   on potential savings.
3. **Avoid redundant work in the disabled crossover path.** The
   [operator](../../crates/irongolem/src/golem/optimisers/genetic/operators/crossover.rs)
   still pairs, compares and clones parents at zero probability. Its
   entire path measured 52.26 ms. The existing condition draws a random
   value only for unequal graphs and compares using `<=`. A naive early
   return can change the random stream and the zero boundary. Test
   seeded traces before adopting any shortcut.
4. **Reduce retained state, then revisit selection at scale.** Releasing
   the optimizer and results freed a median 14.91 MiB of live heap on
   CPU 8, followed by 5.39 MiB for cache release. Measure shared immutable
   history rows or compact ordered graph keys with the same lineage and
   serialization tests. [SPEA2](../../crates/irongolem/src/golem/optimisers/genetic/operators/selection.rs)
   also stores pairwise dominators. Its selection cost rose from 3.27 ms
   at 128 deep graphs to 31.96 ms at 512. Test bounded scratch storage
   before extrapolating beyond this grid.

These recommendations are hypotheses. No improvement from them has
been included in the measurements.

## Verification and handoff

The main session integrated the local tree on `48c83b4` through 019.
The [manifest](../../benchmarks/019-search-profile/data/environment.json) records the release executable
and source hashes on macOS 26.6.2 with Rust 1.85 and the M3 Pro.
The [quickstart](quickstart.md) reproduces the protocol.

- All 12 preflight searches passed. The [runner](../../benchmarks/019-search-profile/run.py) verified the
  same executable and device before starting 72 warm-up and 360 measured
  searches. The [audit](../../benchmarks/019-search-profile/audit.py) reconciled 564,480 measured requests,
  242,268 submissions, 322,212 prior-cache hits and zero failed or
  inherited evaluations. Each backend submitted 60,567 rows.
  The first audit draft counted an extra active population after partial
  priming. Counting the primed initial population corrected the audit.
  Raw observations and the timing protocol were unchanged. Five damaged
  copies with missing work, incorrect order, a changed score digest,
  excessive buffer memory or inconsistent timing all failed the audit.
- The 017 and 018 archived audits and the live Metal replays passed in
  the ordinary Metal build. The interactive report was rendered in Chrome
  and all 72 selections matched the summary CSV.
- Debug and release passed 250 default and 258 Metal-enabled checks each.
  The profiled workspace also passed 258 in each mode. Two release example
  tests covered graph construction and cache parity. The existing 17
  ignored tests and three test-crate warnings remain. Formatting, strict
  Clippy, Rustdoc and twenty seeded processes with 24 focused checks each
  passed. The ordered trace digest stayed `342a2095835f714d`.
- GOLEM 0.5.0 at `2ee6d82b9e4846598020e39d5f052bef2669a7e7` reproduced
  the 014 fixture and passed 85 tests with 300 warnings. All 30 fixed traces
  matched. The 014 and 015 examples agreed.
- The 147 earlier FEDOT tests passed. Live checks against
  `d1875e7a1ba49c94d13c51d97ec78829bf459ca8` matched fixed graphs,
  branching and row alignment, and the five student folds. Both 60-second
  cutoffs and cleanup fixtures passed. The 011 and 012 audits matched
  byte for byte. Holdouts stayed sealed. No timed AutoML searches were
  repeated.

Self-review scored 95/100. Review added nested mutation timings, checked
the paired results against the aggregate medians and tested all 72
interactive profile selections. The result is ready for review. The next
recommended milestone is parity-preserving graph equality optimization.
