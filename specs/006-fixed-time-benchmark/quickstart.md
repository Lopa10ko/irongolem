# Fixed-time benchmark acceptance commands

Use these commands after the matching [implementation tasks](tasks.md)
land. Start at the repository root. Set `PILOT_PYTHON`, `FEDOT_ROOT`
and `GOLEM_ROOT` to the [pinned environment](plan.md#technical-context).
Put the two archives outside the run directory, under the names
`uci-ann-thyroid.zip` and `uci-wine-quality-white.zip` in
`SOURCE_DIR`. Set `PILOT_OUT` to a fresh suite path.

## Verify deadline accounting and process cleanup

```sh
set -eu
CV=benchmarks/fedot_pilot/cv_benchmark.py
TIMED=benchmarks/fedot_pilot/timed.py
PINS=benchmarks/006-fixed-time-benchmark/data
RUST_PILOT="$PWD/target/release/fedot_pilot"

cargo test --locked -p irongolem-tests --test unit bounded_search
cargo test --locked -p irongolem-bench --bin fedot_pilot
cargo build --locked --release -p irongolem-bench --bin fedot_pilot
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_timed.py
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_timed.py --process-fixtures --rust-binary "$RUST_PILOT"
```

The controlled fixtures cover exact cutoff, preserved completions, no
admission after cutoff and correct treatment of duplicates and partial
fits. Short process fixtures force cancellation during startup and
fitting and check that the group is gone within 2.000 seconds. Exercise
both entry points at the actual 60-second deadline using synthetic
work. Save the terminal records before enabling benchmark work.

## Prepare the pins and check live fold parity

```sh
"$PILOT_PYTHON" -B "$CV" prepare --source-dir "$SOURCE_DIR" --pins "$PINS" \
  --suite "$PILOT_OUT" --rust-binary "$RUST_PILOT"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/graph_catalogue.py --output "$PILOT_OUT/graph-catalogue.json"
SEAL_DIR=$(mktemp -d)
for dataset in ann-thyroid wine-quality-white; do
  mv "$PILOT_OUT/$dataset/sealed" "$SEAL_DIR/$dataset"
done
for dataset in ann-thyroid wine-quality-white; do
  work="$PILOT_OUT/$dataset"
  "$RUST_PILOT" --python "$PILOT_PYTHON" --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
    --split-manifest "$work/development/split.json" --cv-folds "$work/development/folds.json" \
    --branching-catalogue "$PILOT_OUT/graph-catalogue.json" --verify-cv-batch \
    --output "$work/cv-parity.json"
  "$PILOT_PYTHON" -B "$CV" verify-parity --development "$work/development" \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" --report "$work/cv-parity.json"
done
```

Require the five-fold direct FEDOT comparison, row alignment, root matrix
digests and pooled F1. Persist the best-starter evidence for both
datasets. Keep the sealed test directory available only to the scoring
step.

## Run seed 1 first, then complete the schedule

```sh
run_pair() {
  dataset="$1"
  seed="$2"
  if [ "$((seed % 2))" -eq 1 ]; then driver_order="rust golem"; else driver_order="golem rust"; fi
  for driver in $driver_order; do
    "$PILOT_PYTHON" -B "$TIMED" run --suite "$PILOT_OUT" --pins "$PINS" \
      --dataset "$dataset" --driver "$driver" --seed "$seed" \
      --rust-binary "$RUST_PILOT" --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"
  done
}

for dataset in ann-thyroid wine-quality-white; do
  run_pair "$dataset" 1
done
"$PILOT_PYTHON" -B "$TIMED" audit --suite "$PILOT_OUT" --pins "$PINS" --through 1
```

Audit both seed 1 pairs against the event records. Confirm the shared
timing definition, cutoff, resource release, totals, distinct counts,
and winner selection. A valid timed run with zero completed
evaluations has an unavailable winner. Keep the two seed 1 pairs in
the official schedule.

```sh
for seed in 2 3 4 5 6 7 8 9 10; do
  for dataset in ann-thyroid wine-quality-white; do
    run_pair "$dataset" "$seed"
  done
done
"$PILOT_PYTHON" -B "$TIMED" audit --suite "$PILOT_OUT" --pins "$PINS" --through 10
```

Run the schedule serially. Preserve terminal failures and their logs.
Resolve a failed acceptance gate before expanding the measured suite.

## Freeze and score both holdouts

```sh
"$PILOT_PYTHON" -B "$CV" freeze --suite "$PILOT_OUT" --pins "$PINS"
"$PILOT_PYTHON" -B "$CV" score --suite "$PILOT_OUT" --pins "$PINS" --seal-root "$SEAL_DIR" \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"
"$PILOT_PYTHON" -B "$CV" compare --suite "$PILOT_OUT" --pins "$PINS"
```

Check both starter records and all 40 terminal digests before scoring.
Verify the cross-dataset refit, feature, prediction and label sequence.
Recompute on-time counts, held-out F1, paired differences and all six
adjusted intervals. See the [contract](contracts/timed-benchmark.md).
