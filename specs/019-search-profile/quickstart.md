# Reproduce Spec 019

## Inspect the saved run

Open the [interactive report](../../benchmarks/019-search-profile/profile.html) in a browser. Select a population,
graph length, cache and backend. The report works offline and contains the
[summary table](../../benchmarks/019-search-profile/data/summary.csv). From the repository root, an independent
Python standard-library check can regenerate the table on any platform.

```sh
set -e
bench=benchmarks/019-search-profile
out=$(mktemp -d)
python3 "$bench/audit.py" > "$out/summary.csv"
cmp "$bench/data/summary.csv" "$out/summary.csv"
```

The [audit](../../benchmarks/019-search-profile/audit.py) expects 12 [preflight records](../../benchmarks/019-search-profile/data/preflight.jsonl)
and 432 [matrix records](../../benchmarks/019-search-profile/data/matrix.jsonl). It checks order, all seven
evaluated populations per search, scores, archive and lineage digests,
hits, dispatches, remaining queue pairs, timing partitions and memory.
The [manifest](../../benchmarks/019-search-profile/data/environment.json) identifies the measured build,
source checksums, hardware and raw artifacts.

## Repeat the experiment

Run on macOS with a visible Metal device. This comparison uses the release
[Rust example](../../benchmarks/search_profile/apple.rs).
Set `DEVICE` to a numeric registry ID returned by the listing command.
The measured M3 Pro was available only outside the sandbox.

```sh
set -e
cargo build --locked --release -p irongolem-bench --features search-profile --example search_profile
cargo run --quiet --locked --release -p irongolem-bench --features metal --example metal_eval -- --list
```

Use a new directory and an otherwise idle machine. The runner refuses
to overwrite previous observations. The same executable, runner and
device must pass verification before the matrix starts.

```sh
set -e
bench=benchmarks/019-search-profile
out=$(mktemp -d)
python3 "$bench/run.py" --verify --device "$DEVICE" --output "$out"
python3 "$bench/run.py" --suite --device "$DEVICE" --output "$out"
python3 "$bench/audit.py" "$out" > "$out/summary.csv"
```

The [runner](../../benchmarks/019-search-profile/run.py) launches a fresh process for each configuration.
It writes a row after each search. If validation fails, keep the output
for diagnosis. A finished series contains all 18 cells, each with a
warm-up and five paired measured seeds for each of four arms. The
warm-up exercises the host and caches at the OS level. Each measured
process creates its own backend. The timer includes graph construction
and the entire optimizer call. Read [the measurement boundaries](progress.md)
before comparing with the earlier batching benchmark.

## Read the profiles

- `length` is the minimum node count. The other lengths are one and two
  nodes longer. `prime` is the number of generations in a preceding
  restart. Zero means no preceding run. Positive values include its
  initial population as well. `seed` zero is a warm-up in the matrix.
- `setup_ns` includes the shared input, pool or Metal pipeline and cache
  construction. `prime_ns` covers the prior search when present.
  Neither appears in `elapsed_ns`.
- `init_ns` covers starting graphs, optimizer and evaluator construction.
  Add it to the evaluation, offspring, survival, archive and history times
  and `other_ns` to reproduce elapsed time. Backend time plus `host_ns`
  gives evaluation. The mutation, parent selection and crossover counters
  are part of offspring time. The async preparation overlap is a diagnostic
  interval within backend work. Never add nested counters to elapsed time.
- `memory` gives process high-water RSS, current RSS and allocator bytes
  in use at five boundaries. `initial` follows setup, `before` follows
  priming, and `after` immediately follows the timer. `released` follows
  signature verification and release of the optimizer, front and device
  buffers. `empty` follows release of the cache. Use `after.peak_rss_bytes`
  for a process peak through completion. RSS includes setup and priming.
  The allocator snapshots include all macOS malloc zones and omit other
  forms of memory. Device data buffers have a separate accounting limit.
- Each CSV row covers five measured searches. Request, submission, batch
  and adjacent pair counts are sums. The hit percentage is the mean of
  per-seed percentages. Times ending in `_ms` are medians unless labeled
  mean, min or max. A ratio above one means the row has a smaller median
  than the named control. Wins are strict paired comparisons by seed.
- The [timers](../../crates/irongolem/src/golem/optimisers/profile.rs)
  compile only with `search-profile`. Call `profile::take()` before
  and after a search on the coordinating thread to reset and read its
  counters. The feature instruments execution and computes a score digest.
  Use the ordinary build for uninstrumented deployment.

## Development checks

```sh
cargo test --locked --workspace
cargo test --locked --release --workspace -- --test-threads=1
cargo test --locked --workspace --features irongolem/metal -- --test-threads=1
cargo test --locked --release --workspace --features irongolem/metal -- --test-threads=1
cargo test --locked --workspace --features irongolem/search-profile -- --test-threads=1
cargo test --locked --release --workspace --features irongolem/search-profile -- --test-threads=1
cargo test --locked --release -p irongolem-bench --features search-profile --example search_profile
cargo fmt --all -- --check
cargo clippy --locked -p irongolem -p test-support -p irongolem-bench --features irongolem-bench/search-profile --all-targets -- -D warnings
RUSTDOCFLAGS="-D warnings" cargo doc --locked -p irongolem --features search-profile --no-deps
```
