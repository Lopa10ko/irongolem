# Acceptance commands for blocked promotions

Run from the repository root after implementation. Set `PILOT_PYTHON`,
`FEDOT_ROOT` and `GOLEM_ROOT` to the [pinned runtime](plan.md#technical-context).
Set `SOURCE_DIR` to the two downloads under the exact filenames in the
[source index](../../benchmarks/010-blocked-promotions/data/sources.json). Use fresh, separate suite, reserve and
holdout directories. The scripts below use the planned
[benchmark contract](contracts/benchmark.md).

## Replay pins, prove cutoff and verify live fold parity

```sh
set -eu
MAIN=benchmarks/fedot_pilot/finalist_benchmark.py
CV=benchmarks/fedot_pilot/cv_benchmark.py
PINS=benchmarks/010-blocked-promotions/data
SUITE="$PWD/benchmarks/results/fedot-blocked-promotions"
RUST_PILOT="$PWD/target/release/fedot_pilot"
SOURCE_DIR=$(cd "$SOURCE_DIR" && pwd -P)
RESERVE_ROOT=$(cd "$(mktemp -d)" && pwd -P)
HOLDOUT_ROOT=$(cd "$(mktemp -d)" && pwd -P)
REHEARSAL_DIR=$(mktemp -d)

run_stage() {
  stage=$1
  shift
  "$PILOT_PYTHON" -B "$MAIN" "$stage" --suite "$SUITE" --pins "$PINS" "$@"
}

cargo test --locked -p irongolem-bench --bin fedot_pilot
cargo build --locked --release -p irongolem-bench --bin fedot_pilot
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_blocked_promotions_data.py --source-dir "$SOURCE_DIR"
for test_name in finalist_confirmation finalist_benchmark finalist_score timed; do
  "$PILOT_PYTHON" -B -m unittest discover -s benchmarks/fedot_pilot -p "test_${test_name}.py"
done
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_timed.py --process-fixtures \
  --rust-binary "$RUST_PILOT" --window-seconds 60
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_finalist_confirmation.py \
  --rehearse --pins "$PINS" --output "$REHEARSAL_DIR" \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"

run_stage prepare --source-dir "$SOURCE_DIR" --rust-binary "$RUST_PILOT" \
  --reserve-root "$RESERVE_ROOT" --holdout-root "$HOLDOUT_ROOT"
for dataset in uci-movement-aal uci-uji-pen-characters-v2; do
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

The fixed-margin fixtures check exact equality and the adjacent lower
stored value. The shortlist fixtures prove one replacement, an
existing below-margin finalist and a case with no replacement. The
seal fixtures reject altered sibling receipts and synthetic attempted
holdout reads. Require valid cold four-fit rehearsals for both shapes,
the 60-second and 30-second cutoff checks, and exact row IDs, labels
and root feature-matrix digests in live parity. Pooled weighted F1
must agree within `1e-8`, including all six starters per dataset.

## Audit both first search blocks and complete search

```sh
run_search() {
  run_stage search --trial "$1" --rust-binary "$RUST_PILOT" \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"
}

run_search 1
run_stage audit-search --through-trial 1
```

Independently verify ten 60-second windows, exact seeds, on-time
row-aligned results, cutoff and group release for both datasets before
continuing.

```sh
for trial in 2 3 4 5 6 7 8 9 10; do run_search "$trial"; done
run_stage audit-search --through-trial 10
run_stage freeze-shortlists
```

Replay the 100 physical windows and independently reconstruct all 20
original and final shortlists. Check the original rank and identity of
each retained, substituted and displaced graph. Require one joint
shortlist receipt before passing either reserve bundle to confirmation.

## Audit both first confirmations and complete confirmation

```sh
run_confirmation() {
  run_stage confirm --trial "$1" --reserve-root "$RESERVE_ROOT" \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"
}

run_confirmation 1
run_stage audit-confirm --through-trial 1
```

Independently verify that there is one terminal outcome per dataset,
at most four fit attempts in each, and a 30-second allowance including
the shortlist charge. Replay reserve alignment, both choices and the
ledger digest before continuing.

```sh
for trial in 2 3 4 5 6 7 8 9 10; do run_confirmation "$trial"; done
run_stage audit-confirm --through-trial 10
```

## Freeze decisions and report with both holdouts sealed

```sh
run_stage freeze
run_stage compare
test -s "$SUITE/selection.sha256"
test -s "$SUITE/comparison.md"
for artifact in test-refits test-predictions test-results; do
  test ! -e "$SUITE/$artifact.json"
done
```

Replay all 40 choices and two starters independently. Recompute the
block counts across all scheduled trials, paired reserve F1 summaries,
admissions, evaluations and matched budget totals. Verify that every
reserve read follows the joint shortlist receipt and that both
holdouts stay sealed from preparation through completion.
