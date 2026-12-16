# Reproduce Spec 022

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

The [reader](../../benchmarks/022-allocation-reuse/audit.py) checks source and artifact digests recorded for
the runners and diagnostic tools, the archived 021 trajectory per job,
allocation lifetimes and the original 019 audit for each stream.
The [CSV](../../benchmarks/022-allocation-reuse/data/summary.csv) has one row per setting and backend.
[Overall results](../../benchmarks/022-allocation-reuse/data/overall.json) give the target and the full matrix.
Savings use 021 minus 022. A time ratio over one favors 022. RSS includes
setup and priming through the end of the search. Heap is a point sample.
See the [019 field definitions](../019-search-profile/quickstart.md).

## Repeat the allocation diagnostic

Use macOS, Git and Rust 1.85. From the 023 checkout, restore the 022
sources matching the [manifest](../../benchmarks/022-allocation-reuse/data/environment.json)
in a temporary directory. The original host used MacOSX15.4.sdk. If needed, set
`SDKROOT` to the installed SDK path. Each [diagnostic](../../benchmarks/022-allocation-reuse/diagnose.py)
builds in a new temporary directory and runs the existing CPU case.

```sh
set -e
out=$(mktemp -d)
python3 benchmarks/023-structural-variation/restore.py "$out/control"
bench="$out/control/benchmarks/022-allocation-reuse"
for version in baseline reuse; do
  python3 "$bench/diagnose.py" "$version" > "$out/$version.json"
done
```

The [allocation counter](../../benchmarks/022-allocation-reuse/allocations.rs) tags requests in selected
construction and recording scopes on the coordinating thread. It adds
one byte to each allocation so a later deallocation can subtract the
original requested size from the correct site. The counters exclude
the tag itself. Reallocation is counted as a new request followed by
release. The four count bins are 1–32, 33–128, 129–512 and over 512
bytes. A site's peak is its own maximum live requested bytes. Peaks
need not coincide. Time and RSS from these builds are excluded.

The cold, seed 1 diagnostic checks the same ordered search signature as
the 021 archive, then drops the front and history, optimizer and cache
separately. Compare `samples` by boundary and site. The eight `recorded`
snapshots cover initial assumptions, six generations and final choices.
The remaining snapshots follow return and each cleanup step. Executable
hashes may vary with build paths. The original observations are saved for
[021](../../benchmarks/022-allocation-reuse/data/allocations-baseline.json) and [022](../../benchmarks/022-allocation-reuse/data/allocations-reuse.json).

## Repeat the paired matrix

Use the [shared builder](../../benchmarks/020-graph-equality/build.py). It verifies
the matching sources, compiles the ordinary profiled 022 release,
then reverses the [patch](../../benchmarks/022-allocation-reuse/data/reuse.patch) in the temporary copy and
compiles the 021 control. Neither release includes the allocation counter.

```sh
set -e
bench=benchmarks/022-allocation-reuse
out=$(mktemp -d)
python3 benchmarks/020-graph-equality/build.py --compare-reuse --bin-dir "$out/bin"
cargo run --locked --release -p irongolem-bench --features metal --example metal_eval -- --list
```

Use a listed numeric registry ID as `DEVICE`. Use the same binaries
for preflight and measurement on an otherwise idle machine. This Mac
exposed the Metal device only on the host.

```sh
set -e
python3 "$bench/run.py" --verify --device "$DEVICE" --bin-dir "$out/bin" --output "$out/runs"
python3 "$bench/run.py" --suite --device "$DEVICE" --bin-dir "$out/bin" --output "$out/runs"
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
