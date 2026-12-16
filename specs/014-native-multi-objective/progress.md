# Spec 014 verification · 2026-12-15

The integrated working tree extends `48c83b4` and the local changes
through Spec 013. One reviewer implemented the independent Python
[replay](../../benchmarks/014-native-multi-objective/reference.py) and [fixture](../../benchmarks/014-native-multi-objective/data/reference.json). The main
session wrote the spec, Rust library changes, example and tests, reran
the comparison and checked the earlier milestones. All assignments are
complete. See the [reproduction steps](quickstart.md).

## What matched GOLEM 0.5.0

The clean Python checkout at `2ee6d82b9e4846598020e39d5f052bef2669a7e7`
reproduced the JSON byte for byte. It covers five dominance comparisons,
three archive sequences, five selection cases, overlapping parents and
offspring, one full generation and the two differences below. The script
also checks metric order, archive capacity and identity across generations.

| Steady-state run | Python and Rust, in order |
| --- | --- |
| Parents | 0, 1, 2, 3, 4, 5 |
| Evaluated offspring | 6, 7, 8, 9, 10, 11 |
| Survivors | 6, 7, 8, 11, 0, 2 |
| Returned Pareto front | 0, 6, 11, 7, 8, 2 |
| Loss and complexity | (0, 6), (1, 5), (1.5, 4), (2, 2), (5, 1), (6, 0) |

Both optimizers evaluated the same 12 graphs once each. The single-worker
check compared call order. The two-worker check allowed calls to start
out of order and compared the sorted graph labels. The Python mutation and Rust
single-node replacement produced the same six new graphs by construction.
This tests decisions under equal inputs. It does not establish parity
for arbitrary stochastic runs. The Rust front also matched with two
CPU workers and with history disabled. Reloading history preserved
the scores, archive IDs and final choices. With generational replacement
all six offspring survived and the archive still retained both extremes.

## Deliberate differences

| Case | GOLEM 0.5.0 | Rust |
| --- | --- | --- |
| Add (10, 1) to a full two-place archive containing (1, 8) and (3, 4) | Evicts (3, 4) first | Keeps both incumbents after comparing all three primary scores |
| Select two from (1, 1), (2, 4), (10, 2), (3, 5) | Selects indices 0 and 1 | Selects 0 and 2 using distances to earlier and later neighbors |

Python leaves some earlier distances at zero. Rust uses the second
nearest neighbor in this four-point example. The two candidates tied
on strength have squared distances 10 and 68 to their second neighbors.
The more isolated candidate wins. Both outcomes remain in the fixture.

## Regression checks

- The baseline passed 211 Rust checks. Six focused cases first failed
  against the earlier code. Five more failures during review covered
  nearly equal scores, failed parallel calls, defaults, scalar SPEA2
  and reuse of a completed optimizer. All 16 new tests now pass,
  including a three-metric archive compared with pairwise dominance
  after each batch, in both insertion orders.
- Debug and release each passed 227 checks across the workspace, with
  the same 17 ignored. Debug also passed with the default parallel
  test harness. Formatting and strict Clippy passed for the core,
  test support and benchmark crates. The unit test crate retained
  three pre-existing compiler warnings.
- The pinned Python suites passed 85 tests with 300 warnings. All
  30 fixed core traces agreed. The 013 reproduction check printed
  `342a2095835f714d` in 20 separate processes. The previous native example
  still completed three generations. The new example evolved a three-node
  chain with zero error that was absent from the starting graphs.
- Earlier FEDOT checks passed 84 policy and protocol tests, 28 baseline
  and evaluator tests, and 35 pinned data checks. With FEDOT at
  `d1875e7a1ba49c94d13c51d97ec78829bf459ca8`, the rebuilt Rust pilot
  matched direct FEDOT labels and F1 on four fixed graphs, passed DAG
  and row-alignment checks, and matched five student folds and both
  drivers' six starters. These checks used development data.
- The process tests passed for a blocked startup, a child that ignored
  termination and both 60-second driver deadlines. All four process
  groups exited within the two-second cleanup limit.
- The 011 and 012 independent replays matched the saved cache audits.
  Holdouts stayed sealed. The full timed searches were not repeated.
  No speedup or holdout improvement is claimed.

## Handoff

The verification logs (`benchmarks/results/native-multi-objective/`)
are local. The fixture and Rust tests suffice to rerun the deterministic
checks offline once the Cargo dependencies are cached. No glossary,
reference code or earlier search policy changed.

Self-review scored 95/100. The review fixed duplicate failed evaluations
and protected strict improvements from approximate equality. Remaining
limits include quadratic pairwise storage for large fronts and the
controlled mutation used in the comparison. The next step is to check
the batch evaluator against the same multi-objective trace before
measuring GPU throughput.
