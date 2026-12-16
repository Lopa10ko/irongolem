# Spec 018 verification · 2026-12-15

**The asynchronous evaluator won all ten paired rounds against the
synchronous control at each group count.** At the preselected 64 groups
per graph it delivered 1.58× the synchronous median and 2.06× the
eight-worker Rust CPU median. The best observed median came from
16 groups, 1.5% ahead of 64 groups, with less scratch space.

These results apply to consecutive arithmetic batches on one Apple
M3 Pro. CPU evaluation remains the default. The optimizer passed live
parity checks. Its end-to-end search speed remains an open question.

## Comparison

The [runner](../../benchmarks/metal_eval/apple/overlap.rs)
used the [017 inputs and CPU controls](../../benchmarks/metal_eval/apple/benchmark.rs).
Each observation covered eight consecutive batches of 256 branching
arithmetic graphs, each evaluated on 16,384 f32 input and target pairs.
All arms repeated the same graph programs with separate request IDs.
Caching was off. The ten arms ran twice for warm-up and ten times for
measurement, with each arm occupying every position once in the measured
rounds. Each produced 20,480 successful measured rows and zero failures.

| Backend | Mean graphs/s | Median graphs/s | Median per eight batches, ms | Peak Metal data, KiB |
| --- | ---: | ---: | ---: | ---: |
| CPU, 2 workers | 155,968 | 155,480 | 13.172 | — |
| CPU, 8 workers | 356,981 | 355,831 | 5.756 | — |
| Synchronous, 1 group | 414,131 | 409,242 | 5.004 | 144 |
| Asynchronous, 1 group | 657,612 | 677,037 | 3.026 | 288 |
| Synchronous, 4 groups | 463,980 | 476,484 | 4.298 | 144 |
| Asynchronous, 4 groups | 630,936 | 661,246 | 3.097 | 288 |
| Synchronous, 16 groups | 468,967 | 473,077 | 4.331 | 160 |
| **Asynchronous, 16 groups** | **705,869** | **743,072** | **2.756** | **320** |
| Synchronous, 64 groups | 457,551 | 464,791 | 4.408 | 208 |
| Asynchronous, 64 groups | 699,187 | 732,160 | 2.797 | 416 |

The [raw run](../../benchmarks/018-async-evaluation/data/apple-m3-pro.json) records every elapsed time, rate,
error, allocation, copy count and asynchronous command interval. The
[standard-library audit](../../benchmarks/018-async-evaluation/audit.py) reproduced all means and medians from
`2,048 × 10⁹ / elapsed_ns` for the ten measured rounds per arm. The
204,800 measured evaluations all met the CPU tolerance. The 40,960
warm-up evaluations were checked separately. No observations were dropped.

The timer included preparation from indexed graphs, allocation, transfers,
command submission, completion and host-visible scores. Each GPU arm wrote
1,110,112 bytes and read 16,384 bytes per round in shared memory. Synchronous
execution reused one buffer seven times. Asynchronous execution reused two
buffers six times. Both started each round without data buffers. Idle arms
released theirs outside timing. CPU pools and compiled pipelines persisted.
Fixture creation and score validation were outside timing.

The synchronous controls use the unchanged 017 shader, workload and group
counts. Both modes now share the command encoder and result reader. In
[017](../017-metal-kernel-optimization/progress.md) the timer covered one
batch. Here even synchronous 64-group Metal was faster than eight CPU
workers over eight consecutive batches. The paired comparisons above
control for this change in workload. Dividing by the archived 017 rate
would overstate the improvement attributable to asynchronous scheduling.

## Evidence of overlap

The runner uses host uptime in nanoseconds. Each `windows_ns` row records
the start and end of packing and input copies, GPU start and end, and
completion of readback. For each adjacent pair it intersects preparation
of the next batch with execution of the previous command. There are
seven possible overlaps per round and 70 measured pairs per setting.

| Groups | Async / sync median | Faster rounds | Pairs with overlap | Median preparation overlapping GPU, µs per round | Median paired wall time saved, ms |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1.65× | 10/10 | 59/70 | 176.6 | 2.022 |
| 4 | 1.39× | 10/10 | 36/70 | 112.7 | 1.071 |
| 16 | 1.57× | 10/10 | 58/70 | 163.0 | 1.389 |
| 64 | 1.58× | 10/10 | 58/70 | 158.8 | 1.528 |

At 64 groups the summed GPU command durations had a median of 3.885 ms.
The median time covered by their union was 2.577 ms. Concurrent command
intervals explain why adding the durations can exceed wall time. These
intervals show when the device reported work in progress. They cannot
establish simultaneous execution of particular instructions. Overlap of
CPU preparation alone accounts for only part of the observed difference.
One four-group round had no measured preparation overlap and remains
in the result. The sample supports a local throughput comparison only.

## Implementation and parity

- The [scheduler](../../crates/irongolem/src/golem/optimisers/evaluation/batch.rs)
  holds at most two batches of misses. It uses the existing
  [optimizer entry point](../../crates/irongolem/src/golem/optimisers/genetic/gp_optimizer.rs)
  for startup, extension and offspring. FIFO collection preserves the
  order of first successful cache admissions even with reordered rows.
  A failure drains remaining work and returns the original error.
- The [Metal queue](../../crates/irongolem/src/golem/optimisers/evaluation/metal/runtime/pipeline.rs)
  retains each command, buffer and request IDs until completion. Each
  slot has half of one page-rounded budget. Under a 1 MiB cap the
  largest pair used 425,984 bytes. The cap excludes driver memory,
  compiled pipelines and host-side collections.
- In the [hardware replay](../../benchmarks/018-async-evaluation/data/verified.json), every group count matched
  synchronous Metal exactly on the standard batch. The CPU check also
  covered reversed requests with changed operations, a seven-graph tail,
  513 samples and ordered subtraction. All IDs and node counts matched.
  Maximum absolute loss error on the timed workload was 0.000244140625.
  Every row passed `1e-5 + 1e-5 × abs(cpu_loss)`.
- Each backend rejected a total budget one byte below the required
  two-buffer footprint. Empty work, overfill, a malformed second
  submission and an empty collection failed as expected. A valid
  pending batch survived a rejected submission. Overflow affected only
  the offending graph. The [017 replay](../../benchmarks/018-async-evaluation/data/017-replay.json) preserved
  the original kernel and all four streaming results under 64 KiB.
- Each asynchronous setting reproduced the seed 42 six-generation CPU
  search, including the ordered archive and survivors at all eight
  snapshots. The cold run sent 42 evaluations in 14 batches. The warm
  restart had 42 hits and no device work. The [portable tests](../../irongolem-tests/tests/unit/optimizers/multi_objective/batched_multi.rs)
  also cover the pinned 014 generation, history round trip, inherited
  fitness, reversed rows, expired budgets, partial failures and rollback.

## Regression record and handoff

The main session integrated the local work through 018 on
`48c83b4ade198c498d2218bf01638c68d3a7de06`. The three archived reports
record the measured executable, source hashes and host details. The
[quickstart](quickstart.md) reproduces the checks. The processor has
12 CPU cores and 18 GPU cores. The build used Rust 1.85 and metal-rs 0.31.

- The pre-change Metal workspace passed 254 active checks. Debug and
  release now pass 250 default and 258 Metal-enabled checks apiece.
  Default parallel tests, formatting, strict Clippy with both feature
  sets and Rustdoc passed. The existing 17 ignored tests and three
  test-package warnings remain. Twenty fresh processes each passed
  24 focused checks and returned trace digest `342a2095835f714d`.
- GOLEM 0.5.0 at `2ee6d82b9e4846598020e39d5f052bef2669a7e7` reproduced
  the 014 fixture and passed 85 tests with 300 warnings. All 30 fixed
  traces matched. The 014 and 015 examples still agreed.
- FEDOT at `d1875e7a1ba49c94d13c51d97ec78829bf459ca8` passed the live
  fixed-graph, branching, row alignment and student five-fold checks.
  The earlier suites passed 147 tests. Both deadline and both cleanup
  fixtures passed. The 011 and 012 replays matched stored audits byte
  for byte. Holdouts stayed sealed. No timed AutoML searches were rerun.
- Some local regression commands initially wrote scratch logs under
  `benchmarks/results/metal-kernel-optimization/`. The current checks are
  collected under `benchmarks/results/async-evaluation/`. The archived
  017 measurements and hardware replay retained their original hashes.
- The audit rejected five deliberately damaged copies covering a missing
  observation, excess allocation, wrong order, a broken timestamp and
  an incorrect overlap total.

Self-review scored 95/100. Review added checks for initial population
extension, an occupied queue and deadline rejection. The implementation
is ready for review. A useful next test would time complete optimizer
runs over varying population sizes and cache hit rates while checking
archive parity. This would establish how often enough independent work
is available to benefit from two in-flight batches.
