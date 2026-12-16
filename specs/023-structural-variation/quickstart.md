# Check the results for Spec 023

## Verify the operators

Use Rust 1.85 or later from the repository root. The [manifest](../../benchmarks/023-structural-variation/data/environment.json)
records the sources used to measure changes since [022](../../benchmarks/022-allocation-reuse/data/environment.json).

```sh
set -e
cargo test --locked -p irongolem-tests --test unit structural_variation
cargo test --locked --workspace
cargo test --locked --release --workspace -- --test-threads=1
cargo fmt --all -- --check
cargo clippy --locked -p irongolem -p test-support -p irongolem-bench --all-targets -- -D warnings
```

The [structural tests](../../irongolem-tests/tests/unit/optimizers/gp_operators/structural_variation.rs)
check seeded graph edits against fixed expected outputs.
For a failing parity check, inspect the per-graph snapshots before
updating any expected value. They include incoming edges in order and
child lookup order. The three small search tests use edge and node
counts. They need no GPU, dataset or model training.

Use the [022 regression commands](../022-allocation-reuse/quickstart.md)
for Metal, search profiling, Clippy and Rustdoc checks.
The [recorded edit counts](../../benchmarks/023-structural-variation/data/edits.json)
show the work performed by each operator during the original comparison.

## Verify the saved benchmark

From the repository root, use Python 3.10+ and the standard library.
The saved audit needs no GPU. It verifies the [manifest](../../benchmarks/023-structural-variation/data/environment.json),
[preflight certificate](../../benchmarks/023-structural-variation/data/parity.json), exact coverage and order,
work counts, time partitions, memory limits and paired trajectories.
The negative tests alter copies of the observations in memory.

```sh
set -e
bench=benchmarks/023-structural-variation
out=$(mktemp -d)
python3 "$bench/audit.py" > "$out/summary.csv"
python3 "$bench/audit.py" --overall > "$out/overall.json"
cmp "$out/summary.csv" "$bench/data/summary.csv"
cmp "$out/overall.json" "$bench/data/overall.json"
python3 "$bench/test_audit.py"
```

Open [the offline report](../../benchmarks/023-structural-variation/profile.html) for the recorded comparison.
The CSV reports per-setting means and medians over five seeds. The
JSON includes workload totals and the deep 512-individual subset.
Positive paired savings favor 023. For the time percentage use
`100 × (1 − elapsed023 / elapsed022)` per pair.

## Compare existing binaries

For a fresh comparison on a Mac with Metal, set `BIN_DIR` to the directory
containing the `022` and `023` executables.
The 023 comparison requires binaries that report structural edit counts.
To profile the current checkout alone, use the [019 guide](../019-search-profile/quickstart.md#repeat-the-experiment).

```sh
set -e
bench=benchmarks/023-structural-variation
out=$(mktemp -d)
cargo run --locked --release -p irongolem-bench --features metal --example metal_eval -- --list
```

Set `DEVICE` to a listed registry ID. The recorded host used `4294968474`.
Keep the same shell and use a new output directory for each comparison.
The [runner](../../benchmarks/023-structural-variation/run.py) checks the binaries, device, runner and preflight
hashes before it starts the suite. A failed search leaves the partial
log in place. The complete run writes 24 preflight and 864 matrix lines.

```sh
set -e
python3 "$bench/run.py" --verify --device "$DEVICE" --bin-dir "$BIN_DIR" --output "$out/runs"
python3 "$bench/run.py" --suite --device "$DEVICE" --bin-dir "$BIN_DIR" --output "$out/runs"
python3 "$bench/audit.py" "$out/runs" > "$out/observed.csv"
python3 "$bench/audit.py" "$out/runs" --overall > "$out/observed.json"
```

Each JSON line records a job number within the phase, cell, seed,
release, order, backend, counts, digests and stage timings. See the
[controls and arity rules](spec.md#agreed-timing-protocol) and
[results](progress.md). Compare the measured builds within each new run.
