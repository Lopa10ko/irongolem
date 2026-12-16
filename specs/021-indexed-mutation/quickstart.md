# Reproduce Spec 021

From the repository root, open the [interactive comparison](../../benchmarks/021-indexed-mutation/profile.html)
offline or read the [results](progress.md). The audit uses Python 3.10+
with assertions enabled and the 019 and 020 archives. No device is needed
for the saved observations.

```sh
set -e
bench=benchmarks/021-indexed-mutation
out=$(mktemp -d)
python3 "$bench/audit.py" > "$out/summary.csv"
python3 "$bench/audit.py" --overall > "$out/overall.json"
cmp "$out/summary.csv" "$bench/data/summary.csv"
cmp "$out/overall.json" "$bench/data/overall.json"
```

The [CSV](../../benchmarks/021-indexed-mutation/data/summary.csv) pairs the five measured seeds per setting and
backend. The [overall JSON](../../benchmarks/021-indexed-mutation/data/overall.json) uses the 360 individual
pairs. Positive savings mean 020 took longer or used more memory. The
interactive profile displays memory changes as 021 minus 020 in KiB.
`mutation_ms` is the median of each run's sum of `clone_ns`, `change_ns`
and `verify_ns`, converted to milliseconds. The index and private output
are charged to cloning. Operation selection is charged to change. The
index establishes the default DAG rules for supported graphs, which
removes the separate verification pass. Equality is timed separately.
See the [019 measurement boundaries](../019-search-profile/quickstart.md).

## Build and run

Use the full local workspace matching the [manifest](../../benchmarks/021-indexed-mutation/data/environment.json),
including the earlier uncommitted milestones. The base Git commit alone
does not reproduce these sources. The [builder](../../benchmarks/020-graph-equality/build.py)
checks the 019 sources with the final 020 and 021 changes applied in order.
It compiles 021 in a temporary copy, reverses the [patch](../../benchmarks/021-indexed-mutation/data/indexed.patch),
checks the 020 source hashes and builds the control. This leaves the
working checkout intact. Executable hashes can differ by build directory.

On macOS use Rust 1.85 and a visible Metal device. This machine used
`SDKROOT=/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk` and
the host GPU was only visible outside the sandbox.

```sh
set -e
bench=benchmarks/021-indexed-mutation
out=$(mktemp -d)
python3 benchmarks/020-graph-equality/build.py --compare-indexed --bin-dir "$out/bin"
cargo run --locked --release -p irongolem-bench --features metal --example metal_eval -- --list
```

Set `DEVICE` to a listed registry ID and keep the same shell and binaries.
Run preflight before the timed suite. Use an otherwise idle machine.

```sh
set -e
python3 "$bench/run.py" --verify --device "$DEVICE" --bin-dir "$out/bin" --output "$out/runs"
python3 "$bench/run.py" --suite --device "$DEVICE" --bin-dir "$out/bin" --output "$out/runs"
python3 "$bench/audit.py" "$out/runs" > "$out/observed.csv"
python3 "$bench/audit.py" "$out/runs" --overall
```

The runner rejects existing logs and mismatched binaries, archive records
or device IDs. Keep incomplete logs for diagnosis. Run IDs combine the
phase, build and `job` number. Expect 24 preflight and 864 matrix records.
Use the [019 search](../019-search-profile/spec.md) with six generations,
16,384 samples, batches up to 128, two and eight CPU workers or synchronous
and asynchronous Metal with 16 groups per graph. Priming uses zero, three
or six preceding generations. The full-search timer covers construction
through the returned archive. RSS includes setup and priming.

## Regression checks

```sh
set -e
cargo test --locked -p irongolem --lib indexed
cargo test --locked -p irongolem-tests --test unit gp_operators::mutation
cargo test --locked --workspace
cargo test --locked --workspace -- --test-threads=1
cargo test --locked --release --workspace -- --test-threads=1
cargo fmt --all -- --check
cargo clippy --locked -p irongolem -p test-support -p irongolem-bench --all-targets -- -D warnings
for feature in metal search-profile; do
  cargo test --locked --workspace --features "irongolem/$feature" -- --test-threads=1
  cargo test --locked --release --workspace --features "irongolem/$feature" -- --test-threads=1
  cargo clippy --locked -p irongolem -p test-support -p irongolem-bench --all-targets --features "irongolem/$feature" -- -D warnings
  RUSTDOCFLAGS="-D warnings" cargo doc --locked -p irongolem --features "$feature" --no-deps
done
cargo test --locked --release -p irongolem-bench --features search-profile --example search_profile
```

For the reference checks, follow the [014 setup](../014-native-multi-objective/quickstart.md)
and include the two pinned Python operator suites.

```sh
tests="$golem/test/unit/optimizers/gp_operators"
PYTHONPATH="$golem" "$python" -B -m pytest -p no:cacheprovider --disable-warnings -q \
  "$tests/test_mutation.py" "$tests/test_operators_reproducibility.py"
```
