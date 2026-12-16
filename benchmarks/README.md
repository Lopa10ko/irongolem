# Benchmarks

Run commands from the repository root. The numbered directories match
the [specifications](../specs/). Each spec's `quickstart.md` gives the
commands for its benchmark.

| Workload | Entry points |
| --- | --- |
| Core graph search | [Python](bench_custom.py), [Rust](bench_custom.rs), [shared fixture](001-core-graph-search/data/core_graph_search.json) |
| FEDOT classification | [Pilot and tests](fedot_pilot/), [setup](../specs/002-fedot-classification-pilot/quickstart.md), dataset pins in 004–012 |
| Multi-objective search | [GOLEM reference](014-native-multi-objective/reference.py), [replay guide](../specs/014-native-multi-objective/quickstart.md) |
| Metal evaluation | [Rust runner](metal_eval/), [kernel audit](017-metal-kernel-optimization/audit.py), [async audit](018-async-evaluation/audit.py) |
| Search profiling | [Rust runner](search_profile/), [first profile](019-search-profile/profile.html), [structural variation](023-structural-variation/profile.html) |

The `metal_eval` and `search_profile` runners are repository-only Cargo examples.
Build them on macOS from the workspace root with

```sh
cargo build --locked --release -p irongolem-bench --features metal --example metal_eval
cargo build --locked --release -p irongolem-bench --features search-profile --example search_profile
```

Keep local runs in `benchmarks/results/`. Git ignores new files there,
so links to raw run logs in older reports work only where those logs exist.
The numbered directories hold dataset manifests, fixtures and saved
measurements. Use Git and Python 3.10 or later to check all seven saved comparisons
from 017 through 023 without a GPU.

```sh
python3 -B benchmarks/test_replay.py
```

The manifests and patches retain the original paths and hashes.
For the eight pinned files that needed edits, the [replay helper](replay.py)
checks each file against the corresponding [relocated SHA-256 hash](relocations.json).
New runs record the current hashes.

Historical builds for 019–023 use the [Cargo files](019-search-profile/workspace/)
from the benchmark relocation at `233c841`. The helper restores those manifests
and the 0.1.0 lockfile only in temporary workspaces. It also reverses the
[history loader change](019-search-profile/workspace/history.patch) there
and checks the resulting source against the SHA-256 recorded in 019.
Release builds and library tests use the current sources.

## Core graph search

The CPU comparison uses GOLEM 0.5.0 source at
[`2ee6d82b9e48`](https://github.com/aimclub/GOLEM/tree/2ee6d82b9e4846598020e39d5f052bef2669a7e7)
and release-mode Rust 1.85.0 on the same macOS arm64 host. Use the
[quickstart](../specs/001-core-graph-search/quickstart.md) for the exact commands.
The benchmark imports the selected GOLEM source checkout and records the
Python environment. The local run used Python 3.10.18 and met all 22
applicable requirements declared by that checkout.

| Workload | Python mean wall time | Rust mean wall time | Result |
| --- | ---: | ---: | --- |
| Fixed trace, 30 repeats | 0.578 ms | 0.172 ms | All graph and score outputs matched. Rust took about one-third of the time on this trace. |
| Live search, 10 seeds | 4.231 s | 0.336 ms | Both reached fitness 0 on every seed, with 80 successful evaluations per run. |

The fixed trace exercises eight graph cases per repeat, including operation
replacement and deletion with and without reconnection. Its timing includes
graph construction, edits, verification and scoring. The deliberately
disconnected graph gets a raw score for the trace check and is excluded
when choosing the best graph.

Live search starts with the same five graphs and uses one worker, the same
objective and a hard cap of 80 evaluations. GOLEM took 13–15 evolutionary
steps and used its generational inheritance and reproduction retries. Rust
took 15 steps, kept the best parents and offspring, and used no batch retry.
GOLEM's evaluation path also calls `gc.collect()` after each objective call.
The comparison reports wall times and withholds a speedup ratio for the
live runs because the search policies and executed work differ.
The objective itself averaged about 1.00 ms per GOLEM run and 0.0015 ms
per Rust run. [GOLEM evaluation source](https://github.com/aimclub/GOLEM/blob/2ee6d82b9e4846598020e39d5f052bef2669a7e7/golem/core/optimisers/genetic/evaluation.py)

The four JSON reports are written under `benchmarks/results/` as
`core-trace-python.json`, `core-trace-rust.json`, `core-search-python.json`
and `core-search-rust.json`. They include per-trial timings, fitness and
evaluation counts. The local results use a Rust working-tree build and
record its Git baseline and status.

## Original custom graph example

```sh
# Matched custom-graph experiment for Python GOLEM vs Rust irongolem.
#
# Both sides evolve the same toy graphs (`graph_first` … `graph_fifth`) with
# metric `-graph_length` (lower is better). Operators, population size,
# generations, and seeds are aligned. RNGs are **not** identical, so compare
# distributions (mean ± std over trials), not individual graphs.
#
# Prerequisites
#   Python: local `GOLEM/` checkout and a venv (macOS blocks system pip):
#
#     python3 -m venv .venv && source .venv/bin/activate
#     pip install -e GOLEM
#
#   Rust:   `cargo build -p irongolem-bench --release`
#
# 1. Generation-capped run (fair quality comparison)
#
#   python benchmarks/bench_custom.py \
#     --trials 20 --generations 50 --pop-size 20 --n-jobs 1 \
#     --output benchmarks/results/python_custom.json
#
#   cargo run -p irongolem-bench --release -- \
#     --trials 20 --generations 50 --pop-size 20 --n-jobs 1 \
#     --output benchmarks/results/rust_custom.json
#
# 2. Parallel follow-up (same budget, n_jobs=-1)
#    Repeat the commands with `--n-jobs -1` and different `--output` paths.
#
# 3. Compare reports
#
#   cargo run -p irongolem-bench --release -- --compare \
#     benchmarks/results/python_custom.json benchmarks/results/rust_custom.json
#
#   python benchmarks/bench_custom.py --compare \
#     benchmarks/results/python_custom.json benchmarks/results/rust_custom.json
#
# JSON schema (`irongolem.bench.custom.v1`)
#   implementation, problem, params, trials[], summary
#   each trial: seed, wall_seconds, generations, best_fitness, best_graph_size, evaluated_ok
#
# Always use `--release` on the Rust side. Debug builds are not a fair speed test.
```
