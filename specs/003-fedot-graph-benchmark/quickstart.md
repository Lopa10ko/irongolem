# Acceptance commands for the branching benchmark

Start at the irongolem repository root. Set `FEDOT_ROOT` and
`GOLEM_ROOT` to the clean checkouts pinned in the spec, `PILOT_PYTHON` to
the Python environment with those dependencies and scikit-learn 1.6.1,
and `STEEL_ARCHIVE` to the official UCI archive. Use a new `PILOT_OUT`
directory. The previous pilot's run records can stay in their own directory.
[UCI source](https://archive.ics.uci.edu/dataset/198/steel+plates+faults)

For the second split, add `--split-number 2` to `prepare` and use a separate
`PILOT_OUT`. The stratification procedure uses seed 44 for test and 45 for
validation. Its row assignment SHA-256 is
`f35cf0edc71157ad153cb940aabe997e5b0cbbff02ea19d3bc8e1c3156f5d58e`.
Run the same parity check, search schedule, freeze and scoring commands.

For the Optical Digits replication, use a separate `PILOT_OUT` and replace
`--steel-archive "$STEEL_ARCHIVE"` with `--optdigits-archive "$OPTDIGITS_ARCHIVE"`.
The archive must contain UCI's `optdigits.tra` and `optdigits.tes`. The latter
is used intact as the holdout from different writers. A stratified 25%
validation split of `optdigits.tra` uses seed 43, giving 2,867 train, 956
validation and 1,797 test rows. The row assignment SHA-256 is
`fe67ef208302f2c43797c6bd15628ca0382b5ca2e62b6ba4132044024537a7f2`.
[UCI Optical Recognition of Handwritten Digits](https://doi.org/10.24432/C50P49)

## Verify DAG fitting first

```sh
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_dag_evaluator.py \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/branching_benchmark.py prepare \
  --steel-archive "$STEEL_ARCHIVE" --output "$PILOT_OUT"
SEAL_DIR=$(mktemp -d)
mv "$PILOT_OUT/sealed" "$SEAL_DIR/sealed"
cargo build --locked --release -p irongolem-bench --bin fedot_pilot
target/release/fedot_pilot --python "$PILOT_PYTHON" \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
  --split-manifest "$PILOT_OUT/development/split.json" --verify-dag-batch \
  --output "$PILOT_OUT/dag-parity.json"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/branching_benchmark.py verify-parity \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
  --development "$PILOT_OUT/development" --report "$PILOT_OUT/dag-parity.json"
```

Check exact row-indexed labels, F1 within `1e-8`, stable parent order,
a single fit of the shared ancestor, and equality of the ordered and
shuffled-row cases. The negative cases include a missing or duplicate
parent row and score-time targets. Keep the sealed directory unavailable
to the driver and verifier.

## Run the matched searches

```sh
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/graph_catalogue.py \
  --output "$PILOT_OUT/graph-catalogue.json"
cargo test --locked -p irongolem-tests --test unit bounded_search
cargo test --locked -p irongolem-bench --bin fedot_pilot
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_baseline.py --golem-root "$GOLEM_ROOT"

mkdir -p "$PILOT_OUT/runs"
for seed in 1 2 3 4 5 6 7 8 9 10; do
  target/release/fedot_pilot --python "$PILOT_PYTHON" \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
    --split-manifest "$PILOT_OUT/development/split.json" \
    --branching-catalogue "$PILOT_OUT/graph-catalogue.json" \
    --seed "$seed" --output "$PILOT_OUT/runs/rust-$seed.json"
  "$PILOT_PYTHON" -B benchmarks/fedot_pilot/baseline.py \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
    --split-manifest "$PILOT_OUT/development/split.json" \
    --branching-catalogue "$PILOT_OUT/graph-catalogue.json" \
    --seed "$seed" --output "$PILOT_OUT/runs/golem-$seed.json"
done
```

Run on one host under the pinned CPU settings. Preserve terminal failure
records and distinguish failures to write a run record from successful
completion of the schedule. Before freezing, verify each initial
population and every evaluation count, including a partial final batch
in the budget tests. Look for an evaluated new deeper linear graph and
an evaluated new branching graph with lineage from each driver.

## Freeze choices and score the test set

```sh
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_branching_benchmark.py
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/branching_benchmark.py freeze \
  --development "$PILOT_OUT/development" --catalogue "$PILOT_OUT/graph-catalogue.json" \
  --runs "$PILOT_OUT/runs" --selection "$PILOT_OUT/selection.json" \
  --receipt "$PILOT_OUT/selection.sha256"
test -s "$PILOT_OUT/selection.sha256" && mv "$SEAL_DIR/sealed" "$PILOT_OUT/sealed"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/branching_benchmark.py score \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
  --development "$PILOT_OUT/development" --catalogue "$PILOT_OUT/graph-catalogue.json" \
  --runs "$PILOT_OUT/runs" --selection "$PILOT_OUT/selection.json" \
  --receipt "$PILOT_OUT/selection.sha256" --holdout "$PILOT_OUT/sealed" \
  --output "$PILOT_OUT/test-results.json"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/branching_benchmark.py compare \
  --runs "$PILOT_OUT/runs" --selection "$PILOT_OUT/selection.json" \
  --receipt "$PILOT_OUT/selection.sha256" --test-results "$PILOT_OUT/test-results.json" \
  --output "$PILOT_OUT/comparison.md"
```

Verify that scoring succeeded against the frozen choices and that the label
file opened after the predictions were recorded. Compare independent F1
checks for all successful final scores. The comparison records gains
against the starter, shorter runs and the eligible 60-attempt cohort.
Run workspace tests, formatting and strict Clippy and record the results
alongside the benchmark.
