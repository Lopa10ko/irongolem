# Spec 015 verification · 2026-12-15

The working tree extends `48c83b4` with the local milestones through
014. The main session implemented and tested this feature. The
[quickstart](quickstart.md) reproduces the checks with Rust 1.85.0.
The local logs (`benchmarks/results/batched-multi-objective/`) include
the initial failures, release example, workspace results and live checks.

## Spec 014 parity

The clean GOLEM 0.5.0 checkout at
`2ee6d82b9e4846598020e39d5f052bef2669a7e7` reproduced the
[014 fixture](../../benchmarks/014-native-multi-objective/data/reference.json) byte for
byte. Python 3.10.18 ran the reference. Its SHA-256 digest was
`105df2b2ae7fea7f5d5fe7f8ec6f3f4ca05737dd9d67236b05a077d3fa80fb4e`.

The cold CPU runs evaluated graphs 0 through 11 once each. One worker
with a limit of four took four dispatches. Two workers with limits of
six and one took two and twelve dispatches respectively. The overlap
test observed two distinct worker threads inside the metric callback.
The external callback packed the graphs and returned the rows in
reverse order within each chunk.

| Steady-state decision | 014 and batched runs |
| --- | --- |
| Survivors | 6, 7, 8, 11, 0, 2 |
| Pareto archive | 0, 6, 11, 7, 8, 2 |
| Loss and complexity | (0, 6), (1, 5), (1.5, 4), (2, 2), (5, 1), (6, 0) |

The tests also checked parent links, native generations, saved history
and disabled history. Generational inheritance kept offspring 6 through
11 and returned the same archive. The one-parent extension submitted
six fresh graphs and skipped the already evaluated parent once.

## Cache and work accounting

Each row covers five repetitions of one fixed seed. The second fixture
uses the arithmetic chains in the [example](../../crates/irongolem/examples/multi_objective.rs).

| Fixture | Requests | Submitted | Hits | Failed | Physical batches |
| --- | ---: | ---: | ---: | ---: | ---: |
| Pinned 014 generation | 60 | 12 | 48 | 0 | 4 |
| Six-generation example | 210 | 42 | 168 | 0 | 14 |

Each first restart supplied every subsequent hit. The example printed
the same three chains and scores as the ordinary 014 executable. These
are deterministic reuse checks. Different seeds or workloads can change
the hit rate. No wall-clock speedup follows from these counts.

The mixed test reissued two failed rows and reused the two successes.
Changed workload, metric layout, parameters, edge direction and
same-restart or future entries could not supply an incorrect hit. A
missing, duplicate, foreign or short row, or interruption in a later
chunk, left zero entries from that population. An unavailable device
during reproduction returned an error and preserved the initial history.

## Earlier milestones

- The initial workspace passed 227 checks. The integrated workspace
  passed 242 in debug and release, including 15 new checks, 16 Rust
  pilot tests and the cache documentation example. It still has 17
  ignored tests and three pre-existing warnings in the unit test crate.
  The default parallel harness passed too. Formatting, strict Clippy
  for the library, test support and bench, and strict Rustdoc passed.
- All 20 fresh processes passed the 15 new checks plus three seeded
  reproduction and 014 checks. The ordered graph digest stayed
  `342a2095835f714d`. All 30 fixed core traces matched. The pinned
  Python suites passed 85 tests with 300 warnings.
- Earlier Python regressions passed 84 policy and protocol tests, 28
  baseline and evaluator tests, and 35 pinned data tests. The rebuilt
  pilot matched direct FEDOT at `d1875e7a1ba49c94d13c51d97ec78829bf459ca8`
  on four fixed graphs and the DAG fixtures. Row alignment, failed
  folds, five student folds and both drivers' six starters passed.
- The 011 and 012 independent replays matched the saved audit reports
  byte for byte. Holdouts stayed sealed. Both drivers passed the
  60-second cutoff and cleanup tests on synthetic work. The blocked
  startup and resistant child checks passed too. The full timed model
  searches were not rerun.

## Review and next step

Review caught a timeout bypass for a fully cached population and a
source compatibility issue for a standalone scalar error reply. Tests
reproduced both before the fixes. Self-review scored 95/100. The
remaining limits are the caller's responsibility for scope identity,
unbounded cache growth within that scope and device verification.

The [packing test](../../irongolem-tests/tests/unit/optimizers/multi_objective/batched_multi.rs)
exercised parameters, shared parents and local edge indices on the host.
No GPU kernel ran. The next GPU milestone should check a real device
against the CPU reference with explicit precision, memory and timing
controls. Keep packing and transfers in the end-to-end measurement.
