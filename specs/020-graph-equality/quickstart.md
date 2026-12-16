# Reproduce Spec 020

Use the repository root. Start with [the results](progress.md).
The standard-library audit works on any host with Python 3.10+ and the
original [Spec 019 archive](../../benchmarks/019-search-profile/data/).

## Audit the saved observations

```sh
set -e
bench=benchmarks/020-graph-equality
out=$(mktemp -d)
python3 "$bench/audit.py" > "$out/summary.csv"
cmp "$out/summary.csv" "$bench/data/summary.csv"
```

The [reader](../../benchmarks/020-graph-equality/audit.py) checks artifact hashes, restores each build's
streams, checks the rotated build order and matches every row to its
019 reference. It runs the original [019 audit](../../benchmarks/019-search-profile/audit.py)
on each build before calculating paired comparisons. The
[summary CSV](../../benchmarks/020-graph-equality/data/summary.csv) contains 72 rows per build. Each row
holds the five measured seeds for one workload and backend. Times
are milliseconds and memory is in MiB except explicit buffers in KiB.

- `step_paired_speedup` is the median of previous time divided by current
  time within each matching seed. `overall_paired_speedup` uses the fresh
  baseline as the numerator. The baseline uses itself as its reference.
- Positive `paired_saved_ms` means reduced time. The win columns count
  strict wins. Consistency requires at least four wins and a lower median
  time. Backend comparisons follow the separate 019 rule.
- The [019 guide](../019-search-profile/quickstart.md) defines the time
  and memory boundaries, cache priming and all inherited CSV fields.
  The equality timer measures only the post-mutation comparison. Graph
  equality also occurs during crossover and archive maintenance.

To reproduce the headline ratios, use the measured records directly.
Each build's stream follows the same order after the audit above.

```sh
python3 - "$bench/data" <<'PY'
import gzip, json, statistics, sys
from pathlib import Path

def times(build):
    with gzip.open(Path(sys.argv[1]) / build / "matrix.jsonl.gz") as stream:
        return [r["elapsed_ns"] / 1e6 for r in map(json.loads, stream) if not r["warmup"]]

def compare(old, new):
    ratios = [a / b for a, b in zip(old, new, strict=True)]
    return round(statistics.median(ratios), 3), sum(r > 1 for r in ratios)

baseline = previous = times("baseline")
print("build, mean ms, median ms, (step speedup, wins), (overall speedup, wins)")
for name in ("baseline", "equality", "mutation", "crossover"):
    current = times(name)
    print(name, round(statistics.mean(current), 3), round(statistics.median(current), 3),
          compare(previous, current), compare(baseline, current))
    previous = current
PY
```

## Rebuild and remeasure

Use macOS with Rust 1.85, Git, Python and a visible Metal device. This
checkout includes uncommitted earlier milestones. The recorded base commit
alone cannot reconstruct the control. Use the complete source tree matching
the [manifest](../../benchmarks/020-graph-equality/data/environment.json). The [builder](../../benchmarks/020-graph-equality/build.py) copies the
workspace sources to a temporary directory, validates hashes at each step
and reverses the three [incremental patches](../../benchmarks/020-graph-equality/data/changes/) there. The
working checkout stays untouched. Executable hashes may differ with build
directory or toolchain. Each run pins its own binaries at verification.

```sh
set -e
bench=benchmarks/020-graph-equality
out=$(mktemp -d)
python3 "$bench/build.py" --bin-dir "$out/bin"
cargo run --locked --release -p irongolem-bench --features metal --example metal_eval -- --list
```

Set `DEVICE` to a listed registry ID. The measured Mac exposed its GPU
on the host only. Use the same shell and an otherwise idle machine.

```sh
set -e
python3 "$bench/run.py" --verify --device "$DEVICE" --bin-dir "$out/bin" --output "$out/runs"
python3 "$bench/run.py" --suite --device "$DEVICE" --bin-dir "$out/bin" --output "$out/runs"
python3 "$bench/audit.py" "$out/runs" > "$out/comparison.csv"
```

The [runner](../../benchmarks/020-graph-equality/run.py) launches a fresh process for every observation and
writes records as it proceeds. The 48 preflight searches cover the
two-slot, partial-cache and fully primed paths. A complete suite has
432 records for each build. The set of `job` positions across the four
streams covers every index from 0 to 1,727 once. The runner stops at a
mismatched trace or workload and refuses to overwrite an existing stream.

## Regression checks

```sh
cargo test --locked -p irongolem --lib
cargo test --locked -p irongolem-tests --test unit -- dag:: gp_operators:: multi_objective::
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
