# Spec 016 verification · 2026-12-15

The Rust Metal backend ran on the 18-core Apple M3 Pro GPU. The
eight-worker CPU pool delivered **3.32 times the median throughput**
of Metal on this workload. The GPU passed the correctness checks and
missed the throughput target. CPU remains the default.

## Measured workload

The [runner](../../benchmarks/metal_eval/apple/benchmark.rs)
evaluated 256 fixed branching graphs, each on 16,384 input and target
pairs. Each graph shared a square operation across two branches. The
graph ID chose four unary operations, one of three binary merges and
an optional final square. Inputs covered an evenly spaced grid on
[-1, 1) with target 2x²+1. Both implementations used f32, the same
topological instructions and a 256-lane reduction tree.

Each backend ran two warm-ups and ten measured batches. The order
rotated across rounds. Caching was disabled. The timer covered indexed
graph packing through host-visible score rows, including allocation,
input copies, submission, synchronization and output conversion on
Metal. Fixture construction, pool setup, shader compilation and
validation were outside the timer.

| Backend | Mean graphs/s | Median graphs/s | Median batch time | Successful measured rows |
| --- | ---: | ---: | ---: | ---: |
| Rust CPU, 2 workers | 138,747 | 140,009 | 1.828 ms | 2,560 |
| Rust CPU, 8 workers | 351,424 | 352,253 | 0.727 ms | 2,560 |
| Apple Metal | 107,141 | 106,054 | 2.414 ms | 2,560 |

The [raw observations](../../benchmarks/016-metal-evaluation/data/apple-m3-pro.json) include all 36 batches,
the software and hardware versions, registry ID and checksums of the
measured build. A separate calculation reproduced the summary from the
ten per-backend rates `256 × 10⁹ / elapsed_ns`. No trials were dropped.
All rows matched the CPU control within the declared tolerance.

## Where the GPU spent time

| Metal stage | Median time per batch |
| --- | ---: |
| Graph validation and packing | 214.7 µs |
| Buffer allocation | 16.3 µs |
| Copy into shared memory | 12.7 µs |
| Encode, submit and wait | 2,127.4 µs |
| Read and convert scores, including timestamp queries | 17.9 µs |

Metal's command timestamps gave a median 1,506.3 µs on the GPU, already
longer than the complete eight-worker CPU batch. This time falls inside
the submit-and-wait interval. Medians of the stages need not sum to
the median total. This unified-memory Mac copied 138,764 input bytes
and read 2,048 output bytes per batch. These timings describe shared
memory access on this machine. A discrete GPU has a different transfer
path. The measurement covers arithmetic graph evaluation, not training
models or end-to-end AutoML search.

## Correctness and memory review

- The device selector rejected an unknown ID. The hardware command
  completed on registry ID `4294968474`. Reversing the inputs of a
  subtraction yielded the expected distinct results. An overflow
  invalidated only its own row.
- The [native example](../../crates/irongolem/examples/multi_objective.rs)
  used seed 42. Every one of its 42 GPU evaluations matched the CPU
  control. Ordered survivors and Pareto archives matched across eight
  snapshots. Restart one used 14 dispatches. Restart two had 42 hits
  and zero dispatches. The throughput test used a separate uncached path.
- The benchmark requested a 1 MiB cap. Metal reported 147,456 bytes
  allocated for a 140,812-byte payload. During review, the heap estimate
  returned only the payload size. Setup now rounds the usable ceiling
  down to whole host pages before allocation. The [final hardware check](../../benchmarks/016-metal-evaluation/data/verified.json)
  accepted 147,456 bytes and rejected 147,455 before dispatch on this
  16,384-byte-page host.
- Timing preceded that setup guard and the extra full-batch verification.
  The measured 1 MiB ceiling is already page aligned. The kernel and
  timed evaluation loop are unchanged. The new build independently
  rechecked all 256 scores. Maximum absolute loss error was
  0.000030517578125. The largest error divided by its own allowed bound
  was 0.010881. Node counts matched exactly.

## Regression record

The main session integrated the local work through 015 on base
`48c83b4`. [Reproduction steps](quickstart.md) and
local logs (`benchmarks/results/metal-evaluation/`) cover the following.

- Debug and release passed 242 checks each on the default build and
  247 with Metal enabled. The 17 ignored tests and three existing
  test-crate warnings remain. Formatting, strict Clippy and Rustdoc
  passed. The two 015 example modes still printed identical chains.
- GOLEM 0.5.0 at `2ee6d82b9e4846598020e39d5f052bef2669a7e7` reproduced
  the 014 fixture and passed 85 tests with 300 warnings. All 30 fixed
  traces matched. All 20 fresh processes passed 18 focused checks and
  reproduced the previous graph trace digest.
- Earlier FEDOT checks passed 147 tests. The release pilot passed live
  fixed-graph, branching DAG, row alignment and student five-fold parity
  against FEDOT `d1875e7a1ba49c94d13c51d97ec78829bf459ca8`. Both 60-second
  deadline tests and both process cleanup fixtures passed. Independent
  replays of 011 and 012 matched the stored audit reports byte for byte.
  Holdouts stayed sealed. The full timed model searches were not rerun.

Self-review scored 95/100. The review tightened the allocation boundary
and checked every request on hardware. One machine and a single graph
workload limit the performance conclusion. A useful next test would
compare the existing kernel with one that divides a graph's samples
across multiple threadgroups. Keep the CPU controls and include the
extra reduction pass and storage in the comparison.
