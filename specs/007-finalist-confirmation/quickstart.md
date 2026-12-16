# Finalist confirmation acceptance commands

These commands target the planned implementation. Run them from the
repository root after the matching [tasks](tasks.md) land. Set
`PILOT_PYTHON`, `FEDOT_ROOT` and `GOLEM_ROOT` to the
[pinned runtime](plan.md#technical-context). Put the two verified UCI
archives in a separate `SOURCE_DIR` under the names `uci-cmc.zip` and
`uci-deterding-vowel.zip`. Set `PILOT_OUT` to a fresh run directory.

## Cutoff and cold confirmation rehearsal

```sh
set -eu
MAIN=benchmarks/fedot_pilot/finalist_benchmark.py
CV=benchmarks/fedot_pilot/cv_benchmark.py
PINS=benchmarks/007-finalist-confirmation/data
RUST_PILOT="$PWD/target/release/fedot_pilot"
REHEARSAL_DIR=$(mktemp -d)
RESERVE_ROOT=$(mktemp -d)
HOLDOUT_ROOT=$(mktemp -d)

cargo test --locked -p irongolem-tests --test unit bounded_search
cargo test --locked -p irongolem-bench --bin fedot_pilot
cargo build --locked --release -p irongolem-bench --bin fedot_pilot
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_timed.py --process-fixtures \
  --rust-binary "$RUST_PILOT" --window-seconds 60 90
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_finalist_confirmation.py \
  --rehearse --pins "$PINS" --output "$REHEARSAL_DIR" \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"
```

Require both real search entry points to pass 60- and 90-second cutoff
and resource cleanup checks. The two cold rehearsals use separate
labelled fixtures with the same matrix shapes as the planned datasets.
Each must fit and score a starter and three challengers within the
30-second allowance, including shortlist preparation and startup.
The same rehearsal command runs a real blocked confirmation process
to verify the cutoff, cleanup and CV fallback after interruption.
Controlled fixtures verify rejection of a better late score.

## Prepare both datasets and pass live fold parity

```sh
"$PILOT_PYTHON" -B "$MAIN" prepare --suite "$PILOT_OUT" --pins "$PINS" \
  --source-dir "$SOURCE_DIR" --reserve-root "$RESERVE_ROOT" \
  --holdout-root "$HOLDOUT_ROOT" --rust-binary "$RUST_PILOT"
for dataset in uci-cmc uci-deterding-vowel; do
  work="$PILOT_OUT/$dataset"
  "$RUST_PILOT" --python "$PILOT_PYTHON" --fedot-root "$FEDOT_ROOT" \
    --golem-root "$GOLEM_ROOT" --split-manifest "$work/development/split.json" \
    --cv-folds "$work/development/folds.json" \
    --branching-catalogue "$PILOT_OUT/graph-catalogue.json" \
    --verify-cv-batch --output "$work/cv-parity.json"
  "$PILOT_PYTHON" -B "$CV" verify-parity --development "$work/development" \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
    --report "$work/cv-parity.json"
done
```

Check the full split reconstruction, the six starter scores for each
dataset, and exact row-aligned label and root matrix agreement through
the live evaluator. Allow a pooled weighted F1 difference of at most
`1e-8`. Both external data roots stay sealed at this stage.

## Audit trial 1 search windows, then finish the search phase

```sh
run_search_trial() {
  "$PILOT_PYTHON" -B "$MAIN" search --suite "$PILOT_OUT" --pins "$PINS" \
    --trial "$1" --rust-binary "$RUST_PILOT" \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"
}
run_search_trial 1
"$PILOT_PYTHON" -B "$MAIN" audit-search --suite "$PILOT_OUT" --pins "$PINS" --through-trial 1
for trial in 2 3 4 5 6 7 8 9 10; do run_search_trial "$trial"; done
"$PILOT_PYTHON" -B "$MAIN" audit-search --suite "$PILOT_OUT" --pins "$PINS" --through-trial 10
"$PILOT_PYTHON" -B "$MAIN" freeze-shortlists --suite "$PILOT_OUT" --pins "$PINS"
```

Replay the 30 trial 1 windows before the other 270. Check the paired
seeds, policy order, 300/330-second search allocations, fifth-run
60-second checkpoints, cleanup and absence of overlap. Require a global
receipt with 20 terminal shortlist outcomes before either reserve read.

## Confirm finalists, then freeze and score

```sh
run_confirmation_trial() {
  "$PILOT_PYTHON" -B "$MAIN" confirm --suite "$PILOT_OUT" --pins "$PINS" \
    --trial "$1" --reserve-root "$RESERVE_ROOT" \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"
}
run_confirmation_trial 1
"$PILOT_PYTHON" -B "$MAIN" audit-confirm --suite "$PILOT_OUT" --pins "$PINS" --through-trial 1
for trial in 2 3 4 5 6 7 8 9 10; do run_confirmation_trial "$trial"; done
"$PILOT_PYTHON" -B "$MAIN" audit-confirm --suite "$PILOT_OUT" --pins "$PINS" --through-trial 10
"$PILOT_PYTHON" -B "$MAIN" freeze --suite "$PILOT_OUT" --pins "$PINS"
"$PILOT_PYTHON" -B "$MAIN" score --suite "$PILOT_OUT" --pins "$PINS" \
  --reserve-root "$RESERVE_ROOT" --holdout-root "$HOLDOUT_ROOT" \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"
"$PILOT_PYTHON" -B "$MAIN" compare --suite "$PILOT_OUT" --pins "$PINS"
```

For each confirmation, reconcile shortlist time and the remaining
launch-to-cutoff budget. Independently reproduce the final selection or
fallback. Verify the 60 policy-trial outcomes in the final receipt.
Check both refit and prediction barriers. Recompute held-out weighted
F1, mean and median paired differences, evaluation counts and the six
adjusted intervals.
