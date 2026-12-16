# Acceptance commands for diversity-aware shortlisting

Run these commands from the repository root after implementation. Use
an empty `SUITE` directory and the Python, FEDOT and GOLEM paths in the
[plan](plan.md#technical-context). `SOURCE_DIR` contains
`uci-emg-gestures.zip` and `uci-mice-protein-expression.csv` from the
[source manifests](../../benchmarks/008-diversity-aware-shortlisting/data/sources.json). Prepare receives these source
paths. Subsequent stages receive only the paths allowed by the contract.

## Data replay, cutoff and parity

```sh
set -eu
MAIN=benchmarks/fedot_pilot/finalist_benchmark.py
CV=benchmarks/fedot_pilot/cv_benchmark.py
PINS=benchmarks/008-diversity-aware-shortlisting/data
RUST_PILOT="$PWD/target/release/fedot_pilot"
REHEARSAL_DIR=$(mktemp -d)
RESERVE_ROOT=$(mktemp -d)
HOLDOUT_ROOT=$(mktemp -d)

cargo test --locked -p irongolem-bench --bin fedot_pilot
cargo build --locked --release -p irongolem-bench --bin fedot_pilot
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_diversity_data.py --source-dir "$SOURCE_DIR"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_timed.py --process-fixtures \
  --rust-binary "$RUST_PILOT" --window-seconds 60 90
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_finalist_confirmation.py \
  --rehearse --pins "$PINS" --output "$REHEARSAL_DIR" \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"

"$PILOT_PYTHON" -B "$MAIN" prepare --suite "$SUITE" --pins "$PINS" \
  --source-dir "$SOURCE_DIR" --reserve-root "$RESERVE_ROOT" \
  --holdout-root "$HOLDOUT_ROOT" --rust-binary "$RUST_PILOT"
for dataset in uci-emg-gestures uci-mice-protein-expression; do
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

Require byte-for-byte split replay and group and class checks, including
all five fit and validation sets. Both real search drivers must pass the
cutoff and process release checks. Require a blocked 30-second confirmation
fixture and four-fit cold rehearsal per dataset shape before live trials.
Each parity check compares source row IDs, labels, root feature-matrix
digests and weighted F1 within `1e-8`, including all six starters.

## Shared searches and separate confirmation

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
# Independently verify the 30 search windows before advancing.
for trial in 2 3 4 5 6 7 8 9 10; do run_search_trial "$trial"; done
"$PILOT_PYTHON" -B "$MAIN" audit-search --suite "$SUITE" --pins "$PINS" --through-trial 10
"$PILOT_PYTHON" -B "$MAIN" freeze-shortlists --suite "$SUITE" --pins "$PINS"
run_confirmation_trial 1
"$PILOT_PYTHON" -B "$MAIN" audit-confirm --suite "$SUITE" --pins "$PINS" --through-trial 1
# Independently verify both trial 1 confirmation pairs before advancing.
for trial in 2 3 4 5 6 7 8 9 10; do run_confirmation_trial "$trial"; done
"$PILOT_PYTHON" -B "$MAIN" audit-confirm --suite "$SUITE" --pins "$PINS" --through-trial 10
```

The full search receipt binds 300 physical windows. The global shortlist
receipt binds 40 outcomes from 20 shared blocks. Verify that both arms
read the same five journal digests per trial. Each confirmation's launch
allowance plus its own charged shortlist time equals 30 seconds. A
skipped launch still has a terminal record and documented fallback.

## Freeze winners and score

```sh
"$PILOT_PYTHON" -B "$MAIN" freeze --suite "$SUITE" --pins "$PINS"
"$PILOT_PYTHON" -B "$MAIN" score --suite "$SUITE" --pins "$PINS" \
  --reserve-root "$RESERVE_ROOT" --holdout-root "$HOLDOUT_ROOT" \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"
"$PILOT_PYTHON" -B "$MAIN" compare --suite "$SUITE" --pins "$PINS"
```

The freeze binds all 80 timed policy-trial outcomes, 20 provisional CV
winners and both best starters. The first feature read follows both
terminal refits. The first label read follows both saved prediction
sets. Recompute weighted F1 within `1e-8`, physical and policy totals,
reserve diversity, paired differences and the eight adjusted intervals.
