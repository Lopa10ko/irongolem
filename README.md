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

## Evaluate fitness in batches

Use `Objective::multi_objective` to define quality and complexity metrics.
The [batch evaluation guide](specs/015-batched-multi-objective/quickstart.md)
shows how to use the built-in CPU pool or connect an external evaluator.
Both paths use `optimise_batched` and return scores in the objective's
metric order. For asynchronous evaluation, implement `AsyncBatchEvaluator`.
The optimizer can submit two batches at a time and waits for the entire
population before selection.

For independent restarts with a deterministic objective, see the
[batch cache example](crates/irongolem/src/golem/optimisers/genetic/cache.rs)
and [verification steps](specs/012-core-evaluation-cache/quickstart.md).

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
