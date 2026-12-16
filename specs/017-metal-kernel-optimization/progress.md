# Spec 017 verification · 2026-12-15

**Keep CPU evaluation as the default.** The 64-group Metal variant
delivered 2.14× the median throughput of the original kernel and 2.11×
that of two Rust CPU workers. Eight workers were still 23.2% faster
than the best GPU median. The GPU missed the [throughput criterion](spec.md).

## Measured results

The [runner](../../benchmarks/metal_eval/apple/benchmark.rs)
used 256 fixed branching arithmetic graphs × 16,384 samples on an Apple
M3 Pro with 12 CPU cores and 18 GPU cores. The 016 input grid, target
2x²+1, shared parents, ordered binary operations, f32 CPU controls and
original Metal shader stayed fixed. All seven arms ran in rotating order
with caching off. Each completed two warm-ups and ten measured batches,
with 2,560 successful measured graph evaluations and zero failures per arm.

| Backend | Mean graphs/s | Median graphs/s | Median batch, µs | Wins vs 2 CPU | Wins vs 8 CPU | Wins vs original Metal |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Rust CPU, 2 workers | 120,205 | 121,556 | 2,106 | — | 0 | 4 |
| Rust CPU, 8 workers | 311,555 | 316,425 | 809 | 10 | — | 10 |
| Original Metal | 130,793 | 120,215 | 2,130 | 6 | 0 | — |
| Optimized, 1 group | 202,405 | 207,358 | 1,238 | 10 | 0 | 9 |
| Optimized, 4 groups | 220,270 | 246,184 | 1,040 | 10 | 0 | 10 |
| Optimized, 16 groups | 232,312 | 249,232 | 1,027 | 9 | 1 | 9 |
| Optimized, 64 groups | 245,019 | 256,758 | 997 | 10 | 2 | 10 |

Wins compare elapsed times within the same measured round. All comparisons
use controls from this run. The [independent audit](../../benchmarks/017-metal-kernel-optimization/audit.py) checked all
84 observations, device checks, order, counts, transfer sizes, buffer
reuse and errors. It reproduced the means and medians from the ten
individual rates `256 × 10⁹ / elapsed_ns` per arm. The [raw observations](../../benchmarks/017-metal-kernel-optimization/data/apple-m3-pro.json)
include both warm-ups, device ID, source and binary hashes, and the build
environment. The [hardware replay](../../benchmarks/017-metal-kernel-optimization/data/verified.json) preceded timing.

## Where time went

The timer starts with indexed requests and stops when scores are ready
on the host. It includes graph packing, allocation or reuse, upload,
both passes where applicable, waiting and readback. Fixture construction,
pool creation, shader compilation and result validation sit outside it.
Each GPU call writes 138,764 input bytes and reads 2,048 output bytes
in shared memory. These are medians in microseconds.

| Metal kernel | Pack | Allocate or reuse | Upload | Submit and wait | GPU within wait | Readback |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 241.6 | 15.90 | 13.81 | 1,827.4 | 1,503.3 | 15.90 |
| 1 group | 31.6 | 0.10 | 3.62 | 1,183.3 | 838.3 | 16.67 |
| 4 groups | 30.3 | 0.08 | 3.50 | 986.5 | 745.8 | 15.96 |
| 16 groups | 30.3 | 0.06 | 3.54 | 974.5 | 731.3 | 15.85 |
| 64 groups | 30.6 | 0.06 | 3.65 | 953.5 | 737.2 | 15.73 |

The [optimized shader](../../crates/irongolem/src/golem/optimisers/evaluation/metal/vector.metal)
decodes an instruction once per four samples and uses fewer temporary
slots for graphs up to seven nodes. Each group has 64 threads. With
multiple groups, a second GPU pass merges partial sums. The optimized
path also uses a compact graph representation and retains its buffer.
The speedup over original Metal includes all these changes. Comparing
64 groups with the optimized single group gives a further 23.8% higher
median. No individual contribution from instruction decoding was isolated.

Device time falls inside submission and waiting. Stage medians do not
add up to the median batch time. The 16-group variant had the lowest
median GPU command time. The 64-group variant led on host-visible
throughput by 3.0% over 16 groups, with four times as much scratch space.
Ten rounds on one machine cannot establish a universal best group count.
The workload measures arithmetic evaluation only. It excludes model
training and whole-search time.

## Parity and memory

- Every kernel preserved row IDs, node counts, ordered subtraction and
  overflow isolation. Every timed score passed the CPU check. Across
  full batches, the largest absolute loss error was 0.000244140625.
  The largest error divided by its own bound
  `1e-5 + 1e-5 × abs(cpu_loss)` was 0.018213 or less.
- The seed 42 search retained ordered survivors and Pareto archives at
  all eight snapshots of the six-generation run. Each backend submitted
  42 requests in 14 batches and reused all 42 on the second restart.
  Those cache checks were separate from timing.
- The 1 MiB cap applied separately to each evaluator. On this host the
  original and optimized single-group kernels allocated 147,456 bytes.
  The 4-, 16- and 64-group kernels needed 4,096, 16,384 and 65,536 bytes
  of scratch space, bringing their respective allocations to 147,456,
  163,840 and 212,992 bytes. Each kernel rejected a budget one byte
  below its allocation. The device selector rejected an unknown ID.
- The [streaming check](../../benchmarks/metal_eval/apple.rs)
  processed 262,147 pairs (2,097,176 input bytes) over 32 graphs of
  lengths 1–32 under a 65,536-byte Metal data buffer cap. The first
  three variants took 36 tiles each and the 64-group version took 40.
  All reused the first buffer on every subsequent tile. A short tail
  with a distinct final target verified the weighted merge. Maximum
  absolute error was below 1.24 × 10⁻⁸. A bad sample after a valid
  tile returned an error with no partial result or dispatch statistics.
- For 4,096 four-node graphs the [compact packer](../../crates/irongolem/src/golem/optimisers/evaluation/metal/mod.rs)
  generated identical instructions and offsets. These two arrays used
  81,924 bytes versus 262,152 bytes of numeric contents in the five
  original arrays, a 68.75% reduction. This comparison excludes the
  input graphs, allocator overhead and all other process memory.
- The [population test](../../irongolem-tests/tests/unit/optimizers/multi_objective/batched_multi.rs)
  originally restored all 4,097 graphs before the first dispatch. With
  a batch size of 31 it now restores 31 before that call and preserves
  order across hits and reversed replies. A 73-entry cache delivered 73
  hits on restart. Pending cache entries become visible only after a
  successful population. The population itself still scales with its size.
- Full history serialization now borrows individuals and walks ancestors
  iteratively. A [round trip](../../irongolem-tests/tests/unit/optimizers/composing_history.rs)
  preserved 1,024 rows over 64 generations with one shared parent stored
  once. Reads of one metric avoid constructing the entire fitness matrix.
  Saving still builds the JSON output in memory.

## Regression record and handoff

The main session integrated the local work through 017 on base
`48c83b4ade198c498d2218bf01638c68d3a7de06`. The [quickstart](quickstart.md)
gives the commands. Additional local logs are under
`benchmarks/results/metal-kernel-optimization/`.

- Before edits, 247 active checks passed with Metal. After integration,
  debug and release each passed 246 default and 254 Metal-enabled checks.
  The default parallel run also passed. The same 17 ignored tests and
  three test-crate warnings remain. Formatting, both strict Clippy
  configurations and Rustdoc passed. Twenty fresh processes each passed
  20 focused tests with the ordered trace digest `342a2095835f714d`.
- GOLEM 0.5.0 at `2ee6d82b9e4846598020e39d5f052bef2669a7e7` reproduced
  the 014 fixture byte for byte and passed 85 tests with 300 warnings.
  All 30 fixed traces matched. The 014 and 015 examples printed the same
  front. The batched example submitted 42 requests on the first run and
  reused all scores on each of four restarts.
- Earlier FEDOT checks passed 147 tests. Live parity against
  `d1875e7a1ba49c94d13c51d97ec78829bf459ca8` covered the fixed batch,
  DAG row alignment and student five-fold replay. Both 60-second cutoff
  cases and both cleanup fixtures passed. The 011 and 012 replays matched
  their stored audits byte for byte. Holdouts stayed sealed. No timed
  AutoML search was repeated.

Self-review scored 95/100. Review removed per-tile result allocations
and verified failure handling after a completed tile. The remaining
uncertainty is how well the results transfer to other hardware and
graph workloads. The next comparison should test whether overlapping
CPU preparation with GPU commands across independent batches can close
the end-to-end gap under the same total memory ceiling.
