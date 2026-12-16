# Acceptance commands for the cross-validation benchmark

Run these commands after implementing the [tasks](tasks.md). Start at the
irongolem repository root. Set `PILOT_PYTHON` to the environment with
scikit-learn 1.6.1 and the pinned model dependencies. Set `FEDOT_ROOT` and
`GOLEM_ROOT` to the clean checkouts pinned in the [plan](plan.md).
`SOURCE_DIR` holds the official archives under the names `uci-har.zip`
and `uci-students.zip`. Use a fresh `PILOT_OUT` and verify the download
hashes in [sources.json](../../benchmarks/004-cv-winner-selection/data/sources.json).

## Verify input preparation and five-fold parity

```sh
set -eu
CV=benchmarks/fedot_pilot/cv_benchmark.py
PINS=benchmarks/004-cv-winner-selection/data
"$PILOT_PYTHON" -B "$CV" prepare --source-dir "$SOURCE_DIR" --pins "$PINS" --suite "$PILOT_OUT"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/graph_catalogue.py --output "$PILOT_OUT/graph-catalogue.json"
SEAL_DIR=$(mktemp -d)
cargo build --locked --release -p irongolem-bench --bin fedot_pilot
for dataset in har students; do
  work="$PILOT_OUT/$dataset"
  mv "$work/sealed" "$SEAL_DIR/$dataset"
  target/release/fedot_pilot --python "$PILOT_PYTHON" \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
    --split-manifest "$work/development/split.json" --cv-folds "$work/development/folds.json" \
    --branching-catalogue "$PILOT_OUT/graph-catalogue.json" --verify-cv-batch \
    --output "$work/cv-parity.json"
  "$PILOT_PYTHON" -B "$CV" verify-parity --development "$work/development" \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" --report "$work/cv-parity.json"
done
```

Verify the exact held-out and validation row lists against the committed
pins. The live check compares one out-of-fold label per development
row, exact root matrices and pooled F1 within `1e-8`. It also exercises
a shared ancestor, shuffled parent rows and a failed fold. Use synthetic
outcomes to check the full 300-slot path and interrupted batches.

```sh
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_cv_data.py --source-dir "$SOURCE_DIR" --pins "$PINS"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_cv_evaluator.py --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_baseline.py --golem-root "$GOLEM_ROOT"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_cv_benchmark.py
cargo test --locked -p irongolem-bench --bin fedot_pilot
```

## Run the matched searches

```sh
for dataset in har students; do
  work="$PILOT_OUT/$dataset"
  test ! -e "$work/sealed"
  mkdir -p "$work/runs"
  for seed in 1 2 3 4 5 6 7 8 9 10; do
    target/release/fedot_pilot --python "$PILOT_PYTHON" \
      --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
      --split-manifest "$work/development/split.json" --cv-folds "$work/development/folds.json" \
      --branching-catalogue "$PILOT_OUT/graph-catalogue.json" --seed "$seed" \
      --output "$work/runs/rust-$seed.json" || test -s "$work/runs/rust-$seed.json"
    "$PILOT_PYTHON" -B benchmarks/fedot_pilot/baseline.py \
      --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
      --split-manifest "$work/development/split.json" --cv-folds "$work/development/folds.json" \
      --branching-catalogue "$PILOT_OUT/graph-catalogue.json" --seed "$seed" \
      --output "$work/runs/golem-$seed.json" || test -s "$work/runs/golem-$seed.json"
  done
done
```

Use one host and the pinned CPU allocation. Preserve terminal failure
records. Before scoring, reconcile the six starters' 30 slots, a maximum
of 60 submissions over nine steps, and the five outcomes per submitted
individual. A missing terminal file blocks freezing. An incomplete
fit ledger makes the affected pair ineligible for the primary endpoint.

## Freeze, score and check the report

```sh
"$PILOT_PYTHON" -B "$CV" freeze --suite "$PILOT_OUT" --pins "$PINS"
"$PILOT_PYTHON" -B "$CV" score --suite "$PILOT_OUT" --pins "$PINS" --seal-root "$SEAL_DIR" \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"
"$PILOT_PYTHON" -B "$CV" compare --suite "$PILOT_OUT"
```

Independently verify the selection and test F1 and check the phase
timestamps. The two test feature files open after the refit attempts
finish. Label access follows persistence of predictions for both
datasets. The paired report covers gains, regressions, ties and
unavailable results. Compare its reliability decision with fixtures
where both adjusted bounds are positive, just one is positive, a
bound is zero, or a full pair is missing.
