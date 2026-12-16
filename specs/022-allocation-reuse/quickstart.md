# Check the results for Spec 022

Open the [interactive comparison](../../benchmarks/022-allocation-reuse/profile.html) or read the [analysis](progress.md).
From the repository root, verify the saved runs with Python 3.10+ and
assertions enabled. Keep the 019–021 directories available. This
step requires no GPU.

```sh
set -e
bench=benchmarks/022-allocation-reuse
out=$(mktemp -d)
python3 "$bench/audit.py" > "$out/summary.csv"
python3 "$bench/audit.py" --overall > "$out/overall.json"
cmp "$out/summary.csv" "$bench/data/summary.csv"
cmp "$out/overall.json" "$bench/data/overall.json"
```

The [reader](../../benchmarks/022-allocation-reuse/audit.py) checks the saved data hashes,
the 021 trajectory for each job and allocation lifetimes. It also runs
the original 019 audit on each stream.
The [CSV](../../benchmarks/022-allocation-reuse/data/summary.csv) has one row per setting and backend.
[Overall results](../../benchmarks/022-allocation-reuse/data/overall.json) give the target and the full matrix.
Savings use 021 minus 022. A time ratio over one favors 022. RSS includes
setup and priming through the end of the search. Heap is a point sample.
See the [019 field definitions](../019-search-profile/quickstart.md).

## Inspect the allocation diagnostic

The [021](../../benchmarks/022-allocation-reuse/data/allocations-baseline.json)
and [022](../../benchmarks/022-allocation-reuse/data/allocations-reuse.json)
records describe the same cold search with eight CPU workers and seed 1.
The audit checks the eight generation snapshots, allocation totals and
the release of tracked memory after the search.

## Compare existing binaries

For a fresh comparison on a Mac with Metal, set `BIN_DIR` to the directory
containing the `baseline` and `reuse` executables.
To profile the current checkout alone, use the [019 guide](../019-search-profile/quickstart.md#repeat-the-experiment).

```sh
set -e
bench=benchmarks/022-allocation-reuse
out=$(mktemp -d)
cargo run --locked --release -p irongolem-bench --features metal --example metal_eval -- --list
```

Use a listed numeric registry ID as `DEVICE`. Use the same binaries
for preflight and measurement on an otherwise idle machine. This Mac
exposed the Metal device only on the host.

```sh
set -e
python3 "$bench/run.py" --verify --device "$DEVICE" --bin-dir "$BIN_DIR" --output "$out/runs"
python3 "$bench/run.py" --suite --device "$DEVICE" --bin-dir "$BIN_DIR" --output "$out/runs"
python3 "$bench/audit.py" "$out/runs" > "$out/observed.csv"
python3 "$bench/audit.py" "$out/runs" --overall
```

Each row is identified by phase and job. The runner keeps partial logs
for diagnosis and rejects overwrites. Expect 24 preflight records and
864 matrix records, including 144 warm-ups. A full measurement uses
six generations, 16,384 samples, batches up to 128, cold or primed caches,
two and eight CPU workers, and synchronous and asynchronous Metal at
16 groups per graph under a shared 1 MiB data buffer limit.

## Regression checks

```sh
set -e
cargo test --locked -p irongolem --lib indexed
cargo test --locked -p irongolem-tests --test unit -- dag:: gp_operators::mutation
cargo test --locked --workspace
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

The [021 checks](../021-indexed-mutation/quickstart.md) and
[014 reference setup](../014-native-multi-objective/quickstart.md)
give the GOLEM pin and Python commands.
