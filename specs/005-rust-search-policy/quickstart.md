# Acceptance sequence for the Rust search policy

Run these commands after the corresponding [implementation tasks](tasks.md).
Start at the repository root. Set `PILOT_PYTHON` to the pinned Python
environment, `FEDOT_ROOT` and `GOLEM_ROOT` to the clean checkouts listed in
the [plan](plan.md), and `SOURCE_DIR` to the directory containing the
official archives as `uci-vertebral.zip` and `uci-waveform.zip`. Use a
fresh `PILOT_OUT` and keep the raw archives outside it.

## Verify the fixtures, then live fold parity

```sh
set -eu
CV=benchmarks/fedot_pilot/cv_benchmark.py
PINS=benchmarks/005-rust-search-policy/data
RUST_PILOT="$PWD/target/release/fedot_pilot"

cargo test --locked -p irongolem-tests --test unit bounded_search
cargo test --locked -p irongolem-bench --bin fedot_pilot
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_cv_data.py --source-dir "$SOURCE_DIR" --pins "$PINS"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_cv_benchmark.py
cargo build --locked --release -p irongolem-bench --bin fedot_pilot

"$PILOT_PYTHON" -B "$CV" prepare --source-dir "$SOURCE_DIR" --pins "$PINS" \
  --suite "$PILOT_OUT" --rust-binary "$RUST_PILOT"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/graph_catalogue.py --output "$PILOT_OUT/graph-catalogue.json"
SEAL_DIR=$(mktemp -d)
for dataset in vertebral waveform; do
  mv "$PILOT_OUT/$dataset/sealed" "$SEAL_DIR/$dataset"
done
for dataset in vertebral waveform; do
  work="$PILOT_OUT/$dataset"
  "$RUST_PILOT" --python "$PILOT_PYTHON" --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
    --split-manifest "$work/development/split.json" --cv-folds "$work/development/folds.json" \
    --branching-catalogue "$PILOT_OUT/graph-catalogue.json" --verify-cv-batch \
    --output "$work/cv-parity.json"
  "$PILOT_PYTHON" -B "$CV" verify-parity --development "$work/development" \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" --report "$work/cv-parity.json"
done
```

The controlled full-budget fixture exercises sixty distinct dispatches
and a 300-slot ledger. Live parity checks the exact fit and scoring rows,
root matrix digests, out-of-fold predictions and pooled F1, including
failed-fold behavior and the six starter fits across both drivers.

## Verify seed 1 on both datasets before the remaining pairs

Use one host and keep a suite-wide lock for the scheduled searches.
For each scheduled dataset and seed, set `work="$PILOT_OUT/$dataset"`
and run both commands serially. Run Rust first on odd seeds and GOLEM
first on even seeds. Before every Rust launch verify the release binary's
SHA-256 against `policy.json` in the suite. Only pass development paths,
folds and the catalogue to search processes.

```sh
test ! -e "$work/sealed"
mkdir -p "$work/runs"
"$PILOT_PYTHON" -B - "$RUST_PILOT" "$PILOT_OUT/policy.json" <<'PY'
import hashlib
import json
from pathlib import Path
import sys

binary, policy = map(Path, sys.argv[1:])
assert hashlib.sha256(binary.read_bytes()).hexdigest() == json.loads(policy.read_bytes())["rust_binary_sha256"]
PY
"$RUST_PILOT" --python "$PILOT_PYTHON" --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
  --split-manifest "$work/development/split.json" --cv-folds "$work/development/folds.json" \
  --branching-catalogue "$PILOT_OUT/graph-catalogue.json" --search-policy distinct-v1 \
  --seed "$seed" --output "$work/runs/rust-$seed.json"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/baseline.py \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
  --split-manifest "$work/development/split.json" --cv-folds "$work/development/folds.json" \
  --branching-catalogue "$PILOT_OUT/graph-catalogue.json" \
  --seed "$seed" --output "$work/runs/golem-$seed.json"
```

Start with seed 1 on Vertebral and Waveform. Reconcile all 60 submissions,
the five reserved slots per submission, 300 charged slots, 300 confirmed
root invocations and zero unknown root work on each side. Verify Rust
submitted 60 distinct graph IDs and that both sides agree on starter
selection. Keep the two passing pairs as measured results, then run
seeds 2–10 on both datasets. A failure is an explicit terminal outcome.
Preserve failed launches, verify their records and stop at a failed
seed 1 gate. Follow the [plan's restart rule](plan.md#code-paths-and-execution-order)
if a repair changes the policy pin.

## Freeze, score and report

```sh
"$PILOT_PYTHON" -B "$CV" freeze --suite "$PILOT_OUT" --pins "$PINS"
"$PILOT_PYTHON" -B "$CV" score --suite "$PILOT_OUT" --pins "$PINS" --seal-root "$SEAL_DIR" \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"
"$PILOT_PYTHON" -B "$CV" compare --suite "$PILOT_OUT" --pins "$PINS"
```

Audit the suite receipt and its 40 terminal digests before scoring.
Check refit, feature, prediction and label-access order for the two
datasets together. Recompute weighted F1 and both differences from saved
predictions. Verify the four adjusted lower bounds and paired eligibility
against the [benchmark contract](contracts/benchmark.md).
