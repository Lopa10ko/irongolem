# irongolem

Graph Optimiser for Learning and Evolution of Models

Rust reimplementation of evolutionary graph optimization (spec derived from [GOLEM](https://github.com/aimclub/GOLEM)).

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
examples/               # matched Python vs Rust custom-graph bench
```

## Experiments (Python GOLEM vs Rust)

See [`examples/README.md`](examples/README.md). Short version:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e GOLEM

python examples/bench_custom.py --trials 5 --generations 10 --pop-size 5 \
  --output examples/results/python_custom.json

cargo run -p irongolem-bench --release -- --trials 5 --generations 10 --pop-size 5 \
  --output examples/results/rust_custom.json

cargo run -p irongolem-bench --release -- --compare \
  examples/results/python_custom.json examples/results/rust_custom.json
```

This is a **matched toy problem** (same graphs, operators, generation budget). It does not run GOLEM's NetworkX tree-search examples.

## Deferred

See [`irongolem-tests/tests/unit/DEFERRED.md`](irongolem-tests/tests/unit/DEFERRED.md): integration tests, adaptive, tuning, visualisation.

## License

BSD-3-Clause — see [LICENSE](LICENSE).
