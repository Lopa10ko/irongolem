# Acceptance commands for the CV quality gate

Run from the repository root after implementation. Set `PILOT_PYTHON`,
`FEDOT_ROOT` and `GOLEM_ROOT` to the [pinned runtime](plan.md#technical-context).
Set `SOURCE_DIR` to the two downloads named in the [source index](../../benchmarks/009-cv-quality-gate/data/sources.json)
and `SUITE` to a fresh run directory. Keep both data roots outside the suite
and the source directory.

## Replay data, prove cutoff, and verify live parity

```sh
set -eu
MAIN=benchmarks/fedot_pilot/finalist_benchmark.py
CV=benchmarks/fedot_pilot/cv_benchmark.py
PINS=benchmarks/009-cv-quality-gate/data
RUST_PILOT="$PWD/target/release/fedot_pilot"
REHEARSAL_DIR=$(mktemp -d)
RESERVE_ROOT=$(mktemp -d)
HOLDOUT_ROOT=$(mktemp -d)

cargo test --locked -p irongolem-bench --bin fedot_pilot
cargo build --locked --release -p irongolem-bench --bin fedot_pilot
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_quality_gate_data.py --source-dir "$SOURCE_DIR"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_timed.py --process-fixtures \
  --rust-binary "$RUST_PILOT" --window-seconds 60
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_finalist_confirmation.py \
  --rehearse --pins "$PINS" --output "$REHEARSAL_DIR" \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"

"$PILOT_PYTHON" -B "$MAIN" prepare --suite "$SUITE" --pins "$PINS" \
  --source-dir "$SOURCE_DIR" --reserve-root "$RESERVE_ROOT" \
  --holdout-root "$HOLDOUT_ROOT" --rust-binary "$RUST_PILOT"
for dataset in uci-parkinsons-telemonitoring uci-wisdm-watch; do
  work="$SUITE/$dataset"
  "$RUST_PILOT" --python "$PILOT_PYTHON" --fedot-root "$FEDOT_ROOT" \
    --golem-root "$GOLEM_ROOT" --split-manifest "$work/development/split.json" \
    --cv-folds "$work/development/folds.json" \
    --branching-catalogue "$SUITE/graph-catalogue.json" \
    --verify-cv-batch --output "$work/cv-parity.json"
  "$PILOT_PYTHON" -B "$CV" verify-parity --development "$work/development" \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
    --report "$work/cv-parity.json"
done
```

Require byte-for-byte data replay, fit and validation class coverage,
process release and one cold four-fit rehearsal for each workload shape
on synthetic data. The blocked 30-second confirmation fixture must
preserve the shared fallback and release its process group. On live
folds verify row IDs, labels, root feature-matrix digests and pooled F1
within `1e-8`, including the six starters. Check the `0.010` margin policy
before timing.

## Shared search and finalist fits

```sh
run_search_trial() {
  "$PILOT_PYTHON" -B "$MAIN" search --suite "$SUITE" --pins "$PINS" \
    --trial "$1" --rust-binary "$RUST_PILOT" \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"
}
run_confirmation_trial() {
  "$PILOT_PYTHON" -B "$MAIN" confirm --suite "$SUITE" --pins "$PINS" \
    --trial "$1" --reserve-root "$RESERVE_ROOT" \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"
}
run_search_trial 1
"$PILOT_PYTHON" -B "$MAIN" audit-search --suite "$SUITE" --pins "$PINS" --through-trial 1
# Independently verify the 10 trial 1 windows before expanding search.
for trial in 2 3 4 5 6 7 8 9 10; do run_search_trial "$trial"; done
"$PILOT_PYTHON" -B "$MAIN" audit-search --suite "$SUITE" --pins "$PINS" --through-trial 10
"$PILOT_PYTHON" -B "$MAIN" freeze-shortlists --suite "$SUITE" --pins "$PINS"
run_confirmation_trial 1
"$PILOT_PYTHON" -B "$MAIN" audit-confirm --suite "$SUITE" --pins "$PINS" --through-trial 1
# Independently verify the 2 trial 1 confirmations before expanding confirmation.
for trial in 2 3 4 5 6 7 8 9 10; do run_confirmation_trial "$trial"; done
"$PILOT_PYTHON" -B "$MAIN" audit-confirm --suite "$SUITE" --pins "$PINS" --through-trial 10
```

The full receipts bind 100 physical search windows, 20 shortlists and
20 terminal confirmations. Verify the one shared five-window search
block per paired trial. Each launched confirmation plus its charged
shortlist construction receives 30 seconds. An omitted launch still
has a terminal outcome. Both decisions must point to the same input
and confirmation digests and the same fit and score counts.

## Freeze winners and score

```sh
"$PILOT_PYTHON" -B "$MAIN" freeze --suite "$SUITE" --pins "$PINS"
"$PILOT_PYTHON" -B "$MAIN" score --suite "$SUITE" --pins "$PINS" \
  --reserve-root "$RESERVE_ROOT" --holdout-root "$HOLDOUT_ROOT" \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"
"$PILOT_PYTHON" -B "$MAIN" compare --suite "$SUITE" --pins "$PINS"
```

Freeze both starters and all 40 rule outcomes. Verify both terminal
refits precede either feature read and both saved prediction sets
precede either label read. Recompute weighted holdout F1 within `1e-8`,
physical and policy totals, gate decisions, paired statistics and both
adjusted intervals.
