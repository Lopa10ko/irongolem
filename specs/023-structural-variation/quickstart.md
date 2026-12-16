# Reproduce Spec 023

## Verify the operators

Start at the repository root with Rust 1.85, Git and Python 3.10 or later.
The [manifest](../../benchmarks/023-structural-variation/data/environment.json) pins the Rust sources changed since
[022](../../benchmarks/022-allocation-reuse/data/environment.json). The [restore tool](../../benchmarks/023-structural-variation/restore.py)
checks those digests, copies the sources and tests into a new directory,
reverses [only the library changes](../../benchmarks/023-structural-variation/data/structural.patch) there, then
checks every input hash from 019 through 022. The working tree is untouched.
The new tests must pass on both versions.

```sh
set -e
bench=benchmarks/023-structural-variation
out=$(mktemp -d)
python3 "$bench/restore.py" "$out/control"
(cd "$out/control" && cargo test --locked -p irongolem-tests --test unit structural_variation)
cargo test --locked -p irongolem-tests --test unit structural_variation
cargo test --locked --workspace
cargo test --locked --release --workspace -- --test-threads=1
cargo fmt --all -- --check
cargo clippy --locked -p irongolem -p test-support -p irongolem-bench --all-targets -- -D warnings
```

The [structural tests](../../irongolem-tests/tests/unit/optimizers/gp_operators/structural_variation.rs)
use the same fixtures, seed and expected outputs for both versions.
For a failing parity check, inspect the per-graph snapshots before
updating any expected value. They include incoming edges in order and
child lookup order. The three small search tests use edge and node
counts. They need no GPU, dataset or model training.

Use the [022 regression commands](../022-allocation-reuse/quickstart.md)
for additional Metal, search profiling, Clippy and Rustdoc checks. Run
the old allocation diagnostic from the restored directory. The old
[comparison builder](../../benchmarks/020-graph-equality/build.py) can also produce
the 021 and 022 search executables from the current checkout.

```sh
python3 benchmarks/020-graph-equality/build.py --compare-reuse --bin-dir "$out/previous"
python3 benchmarks/022-allocation-reuse/audit.py > "$out/summary.csv"
cmp "$out/summary.csv" benchmarks/022-allocation-reuse/data/summary.csv
```

## Count actual operator work

Run the [diagnostic](../../benchmarks/023-structural-variation/instrument.py) from the root with Python 3.10+ and
compare the two instrumented release tests with the [saved counts](../../benchmarks/023-structural-variation/data/edits.json).
It adds the same [counters](../../benchmarks/023-structural-variation/events.rs) to both temporary source copies.
It checks both frozen search traces and accepted edits, including attempts
that did no work or failed verification. It leaves normal builds unchanged.

```sh
python3 "$bench/instrument.py" > "$out/edits.json"
cmp "$out/edits.json" "$bench/data/edits.json"
```

The original 022 example uses single-operation changes. Running it
checks for regressions but cannot measure active crossover.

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

## Repeat the structural matrix

Use an idle Metal-capable Mac, the matching source tree, Rust 1.85
and the locked Cargo dependencies in the local cache. The original host
used MacOSX15.4.sdk. The [builder](../../benchmarks/023-structural-variation/build.py) checks the source hashes,
applies the same [example changes](../../benchmarks/023-structural-variation/workload.patch) and [instrumentation](../../benchmarks/023-structural-variation/instrument.py)
to temporary copies, then runs the Rust fixture, worker parity and failed
dispatch isolation tests on both releases. It leaves the original
019–022 examples untouched. Build paths may affect executable hashes.

```sh
set -e
bench=benchmarks/023-structural-variation
out=$(mktemp -d)
python3 "$bench/build.py" --bin-dir "$out/bin"
cargo run --locked --release -p irongolem-bench --features metal --example metal_eval -- --list
```

Set `DEVICE` to a listed registry ID. The recorded host used `4294968474`.
Keep the same shell and use a new output directory for each comparison.
The [runner](../../benchmarks/023-structural-variation/run.py) checks the binaries, device, runner and preflight
hashes before it starts the suite. A failed search leaves the partial
log in place. The complete run writes 24 preflight and 864 matrix lines.

```sh
set -e
python3 "$bench/run.py" --verify --device "$DEVICE" --bin-dir "$out/bin" --output "$out/runs"
python3 "$bench/run.py" --suite --device "$DEVICE" --bin-dir "$out/bin" --output "$out/runs"
python3 "$bench/audit.py" "$out/runs" > "$out/observed.csv"
python3 "$bench/audit.py" "$out/runs" --overall > "$out/observed.json"
```

Each JSON line records a job number within the phase, cell, seed,
release, order, backend, counts, digests and stage timings. See the
[controls and arity rules](spec.md#agreed-timing-protocol) and
[results](progress.md). Compare the measured builds within each new run.
