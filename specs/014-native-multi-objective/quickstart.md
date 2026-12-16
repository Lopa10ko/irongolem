# Run a native multi-objective search

Run from the workspace root with Rust 1.85.0 and the workspace lockfile.
The [example](../../crates/irongolem/examples/multi_objective.rs) and the
[Rust tests](../../irongolem-tests/tests/unit/optimizers/multi_objective.rs)
run without Python.

```sh
cargo run --locked --release -p irongolem --example multi_objective
cargo test --locked -p irongolem-tests --test unit optimizers::multi_objective
```

The example minimizes mean squared error and node count. It runs six
generations with two CPU workers. Seed 42 yielded these distinct chains
on the five inputs from −2 through 2.

| Mean squared error | Nodes | Operations |
| ---: | ---: | --- |
| 0.00 | 3 | square → double → increment |
| 1.00 | 2 | square → double |
| 11.80 | 1 | square |

## Use the API

1. Declare the two metric groups with `Objective::multi_objective`.
   Register a callback per name with `with_evaluator` or
   `with_fallible_evaluator`. Use a loss for any metric you want to maximize,
   for example `1.0 - f1`. Read positions from `objective.metric_names()`.
2. Leave `selection_types` empty to select SPEA2 for multiple objectives
   and tournament selection for a single objective. To let offspring
   compete with their parents, choose `Inheritance::SteadyState`.
   Generational inheritance replaces the population with offspring.
3. Use `optimise_individuals` for scored choices or `optimise` for graphs.
   Both return the archive in metric order, which can differ from the
   last population. The optimizer keeps up to `5 * keep_n_best` choices.
   A zero limit keeps the entire front. Equal scores can represent
   different graphs or different native generations.
4. After either call, read `optimizer.populational.best_individuals()`
   to retrieve the scored archive without running the objectives again.
   A completed `EvoGraphOptimizer` rejects a second search. The `Golem`
   facade constructs a fresh optimizer for each call.

## Reproduce the GOLEM comparison

Set `golem` to an absolute path to a clean GOLEM 0.5.0 checkout at
`2ee6d82b9e4846598020e39d5f052bef2669a7e7`. Set `python` to an absolute
path to a Python interpreter with its dependencies and pytest. The
reference run used Python 3.10.18. The [script](../../benchmarks/014-native-multi-objective/reference.py) verifies
the version, revision and import location before constructing the cases.

```sh
set -e
bench="$PWD/benchmarks/014-native-multi-objective"
out=$(mktemp -d)
(
  cd "$out"
  export PYTHONPATH="$golem"
  "$python" -B "$bench/reference.py" "$golem" > observed.json
  cmp observed.json "$bench/data/reference.json"
  tests="$golem/test/unit/optimizers"
  "$python" -B -m pytest -p no:cacheprovider --disable-warnings -q \
    "$tests/fitness/test_fitness.py" "$tests/test_generation_keeper.py" \
    "$tests/test_generation_count.py" "$tests/gp_operators/test_selection.py" \
    "$tests/gp_operators/test_elitism.py" "$tests/gp_operators/test_crossover.py" \
    "$tests/gp_operators/test_reproduction_controller.py"
)
```

The fixture records Python outcomes under `expected`. Only the two
[documented cases](spec.md#reference-and-deliberate-differences) also
have a `corrected` expectation for Rust. The replay uses six starting
graphs with labels 0 through 5. Each produces a graph with its label
increased by six. Compare survivor order and archive order separately.

## Check the workspace

```sh
cargo test --locked --workspace -- --test-threads=1
cargo test --locked --release --workspace -- --test-threads=1
cargo fmt --all -- --check
cargo clippy --locked -p irongolem -p test-support -p irongolem-bench --all-targets -- -D warnings
```

For the cross-process seed check, follow the
[013 commands](../013-native-evolution/quickstart.md). For the earlier
deadline checks, use a separate build directory to preserve any binary
referenced by a saved benchmark.

```sh
scratch=$(mktemp -d)
cargo build --locked --release --target-dir "$scratch" -p irongolem-bench --bin fedot_pilot
"$python" -B benchmarks/fedot_pilot/test_timed.py --process-fixtures \
  --rust-binary "$scratch/release/fedot_pilot" --window-seconds 60
```

The
[verification record](progress.md) lists the earlier benchmark checks
and their limits. No holdout data is needed.
