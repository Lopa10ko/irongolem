# irongolem

Graph Optimiser for Learning and Evolution of Models

Rust reimplementation of evolutionary graph optimization (spec derived from [GOLEM](https://github.com/aimclub/GOLEM)).

## Use the library

The [crate guide](crates/irongolem/README.md) shows how to build a graph with
the 0.2.0 API. To try the current source directly from a Rust project, run

```sh
cargo add irongolem --git https://github.com/Lopa10ko/irongolem.git
```

The commands below run from the root of this repository.

## Rewrite project

- [GOLEM glossary](docs/GOLEM-GLOSSARY.md)
- [Program scope and performance goals](docs/IRONGOLEM-SCOPE.md)
- [Development and agent workflow](docs/DEVELOPMENT-WORKFLOW.md)
- [Rewrite milestones and remaining work](docs/IRONGOLEM-SCOPE.md#rewrite-milestones-and-remaining-work)
- [Core graph search specification](specs/001-core-graph-search/spec.md)

## Run a native search

With the workspace toolchain installed, run the [two-node example](crates/irongolem/examples/native_search.rs).

```sh
cargo run --locked -p irongolem --example native_search
```

It starts with one graph, fills a population of five, then runs three
generations with two CPU workers. Each node named anything other than
`b` adds one to the objective. Lower scores win. The example uses
steady-state inheritance. The default replaces the previous population
with offspring before applying elitism.

To trade prediction error against graph size, run the
[multi-objective example](crates/irongolem/examples/multi_objective.rs).

```sh
cargo run --locked --release -p irongolem --example multi_objective
```

The search evolves chains of arithmetic operations for `2x² + 1`.
`optimise_individuals` returns the Pareto front with both scores and
lineage. The example prints each distinct chain once. See
[Spec 014](specs/014-native-multi-objective/quickstart.md) for the
selection rules and the GOLEM 0.5.0 reference checks.

To repeat the same six generations five times with two CPU workers,
four graphs per batch and one shared evaluation cache, run

```sh
cargo run --locked --release -p irongolem --example multi_objective -- --batched
```

Each restart prints its request, submission and hit counts. Use
[Spec 015](specs/015-batched-multi-objective/quickstart.md) to configure
a different objective or supply a device backend.

For independent restarts with a deterministic objective, see the
[batch cache example](crates/irongolem/src/golem/optimisers/genetic/cache.rs)
and [verification steps](specs/012-core-evaluation-cache/quickstart.md).

## Evaluate arithmetic graphs on Metal

The `metal_eval` and `search_profile` examples belong to the private
`irongolem-bench` package. Run them from a repository checkout. On macOS,
build the optional GPU backend and list visible devices.

```sh
cargo build --locked --release -p irongolem-bench --features metal --example metal_eval
target/release/examples/metal_eval --list
```

Set `DEVICE` to a listed registry ID. The following check caps explicit
GPU buffers at 1 MiB and compares scores and evolutionary decisions with
Rust CPU evaluation.

```sh
target/release/examples/metal_eval --verify --device "$DEVICE" --memory-bytes 1048576
```

To compare the original kernel and 1, 4, 16 or 64 threadgroups per
graph against the same two CPU pools, run the hardware check first.

```sh
runner=target/release/examples/metal_eval
"$runner" --verify-optimized --device "$DEVICE" --memory-bytes 1048576 &&
  "$runner" --benchmark-optimized --device "$DEVICE" --memory-bytes 1048576
```

The [M3 Pro comparison](specs/017-metal-kernel-optimization/progress.md)
measured 256,758 median arithmetic graphs/s with 64 groups and 316,425
with eight CPU workers. **CPU remains the default.** The
[usage guide](specs/017-metal-kernel-optimization/quickstart.md) covers
sample streaming, memory limits and bounded caching.

### Overlap preparation and evaluation

For consecutive batches, `MultiObjectiveEvaluator::asynchronous` lets the
optimizer submit a second batch while Metal evaluates the first. Selection
waits for the whole population. The two data buffers share one limit.

```sh
runner=target/release/examples/metal_eval
"$runner" --verify-async --device "$DEVICE" --memory-bytes 1048576 &&
  "$runner" --benchmark-async --device "$DEVICE" --memory-bytes 1048576
```

In the [eight-batch comparison](specs/018-async-evaluation/progress.md)
on the same Mac, asynchronous Metal with 64 groups reached 732,160 median
graphs/s, compared with 464,791 synchronously and 355,831 on eight CPU
workers. See the [optimizer example](specs/018-async-evaluation/quickstart.md)
for the opt-in API and its limits.

### Profile complete evolutionary searches

The [interactive profile](benchmarks/019-search-profile/profile.html) compares
search time, peak resident memory and cache hits across 18 settings.
On the M3 Pro, asynchronous Metal helped relative to synchronous Metal
at 512 individuals. Neither GPU mode consistently beat both CPU pools.
Offspring generation took the largest share of the eight-worker CPU
searches. See the [analysis](specs/019-search-profile/progress.md) and
[reproduction guide](specs/019-search-profile/quickstart.md).

The optional `search-profile` feature enables the timers. The saved
measurements can be audited without Metal.

```sh
out=$(mktemp -d)
python3 benchmarks/019-search-profile/audit.py > "$out/summary.csv"
cmp "$out/summary.csv" benchmarks/019-search-profile/data/summary.csv
```

### Compare graph equality, mutation and crossover

[Spec 020](specs/020-graph-equality/progress.md) repeated that workload
with four interleaved Rust builds. Structural comparison and faster root
lookup delivered most of the gain. With mutation and crossover changes
included, the median paired speedup was **1.49×** over a fresh Spec 019
control. All 360 measured pairs preserved the search trajectory and
finished faster on the M3 Pro. This workload checks whether to skip
crossover with its probability set to zero.

Use the [interactive comparison](benchmarks/020-graph-equality/profile.html)
to inspect a workload or [audit the four recorded versions](specs/020-graph-equality/quickstart.md).

### Indexed single-operation mutation

[Spec 021](specs/021-indexed-mutation/progress.md) builds a private
candidate from indexed parent links and validates the topology in the
same traversal. The public graph API stays unchanged. Median paired
speedup was **1.52×** over a fresh final Spec 020 build. Median paired
peak RSS rose by 48 KiB, reaching a 600 KiB increase for 512 individuals
with 16–18 nodes. See the [interactive time and memory comparison](benchmarks/021-indexed-mutation/profile.html)
and [benchmark guide](specs/021-indexed-mutation/quickstart.md).

### Memory use in large searches

[Spec 022](specs/022-allocation-reuse/progress.md) reuses mutation
buffers and stores reverse edges in a contiguous list until an edit
needs a map. At 512 individuals and 16–18 nodes, peak RSS fell in
60/60 pairs against a fresh 021 control. The median reductions were
**4.16 MiB of peak memory** and **5.61% of search time**. The smallest
short-graph searches used a median 48 KiB more peak memory.
Explore [timings and allocation lifetimes](benchmarks/022-allocation-reuse/profile.html)
or [verify the recorded comparison](specs/022-allocation-reuse/quickstart.md).

### Structural mutation and crossover

[Spec 023](specs/023-structural-variation/progress.md) reuses private
copies for insertion and subtree exchange. Small edits keep the packed
child list. Across 360 measured pairs against
022, median paired time fell **23.94% for mutation, 15.70% for subtree
crossover and 22.56% for both**. All 120 pairs at population 512 used
less peak memory. [Explore the 72 settings](benchmarks/023-structural-variation/profile.html)
or [verify the recorded comparison](specs/023-structural-variation/quickstart.md).

## Layout

```
Cargo.toml              # workspace root (run cargo here)
crates/
  irongolem/            # GOLEM port (all framework logic)
  test-support/         # test fixtures + helpers
irongolem-tests/        # unit test package + JSON fixtures
benchmarks/             # runners, fixtures, audits and saved measurements
specs/                  # design documents, progress records and reproduction guides
```

## Experiments (Python GOLEM vs Rust)

See the [benchmark guide](benchmarks/README.md) for the full list.
Run the custom graph comparison from the repository root.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e GOLEM

python benchmarks/bench_custom.py --trials 5 --generations 10 --pop-size 5 \
  --output benchmarks/results/python_custom.json

cargo run -p irongolem-bench --release -- --trials 5 --generations 10 --pop-size 5 \
  --output benchmarks/results/rust_custom.json

cargo run -p irongolem-bench --release -- --compare \
  benchmarks/results/python_custom.json benchmarks/results/rust_custom.json
```

This is a **matched toy problem** (same graphs, operators, generation budget). It does not run GOLEM's NetworkX tree-search examples.

## Deferred

See [`irongolem-tests/tests/unit/DEFERRED.md`](irongolem-tests/tests/unit/DEFERRED.md): integration tests, adaptive, tuning, visualisation.

## License

BSD-3-Clause — see [LICENSE](LICENSE).
