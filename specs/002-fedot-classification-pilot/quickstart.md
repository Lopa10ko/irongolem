# Pilot verification commands

Run these checks from the irongolem repository root. Set
`FEDOT_ROOT` and `GOLEM_ROOT` to
clean local checkouts at the commits below, `PILOT_PYTHON` to a Python
interpreter with the pinned FEDOT dependencies and scikit-learn 1.6.1, and
`PILOT_OUT` to a new output directory, such as a directory under the ignored
`benchmarks/results/` path.

```sh
git -C "$FEDOT_ROOT" rev-parse HEAD    # d1875e7a1ba49c94d13c51d97ec78829bf459ca8
git -C "$GOLEM_ROOT" rev-parse HEAD    # 2ee6d82b9e4846598020e39d5f052bef2669a7e7
git -C "$FEDOT_ROOT" status --porcelain
git -C "$GOLEM_ROOT" status --porcelain
mkdir -p "$PILOT_OUT"
cargo build --locked --release -p irongolem-bench --bin fedot_pilot
```

## Verify the evaluator and Rust failure handling

```sh
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_evaluator.py \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT"
cargo test --locked -p irongolem-tests --test unit bounded_search
cargo test --locked -p irongolem-bench --bin fedot_pilot
target/release/fedot_pilot --python "$PILOT_PYTHON" \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
  --verify-batch --output "$PILOT_OUT/fixed-batch.json"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_pilot.py verify-batch \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
  --report "$PILOT_OUT/fixed-batch.json"
```

All four fixed pipelines must round-trip and produce the same labels by row
ID as direct FEDOT calls. Each F1 must agree within `1e-8`. The mixed batch
must show a valid score, a preprocessor-root rejection before fitting and a
forced evaluation failure. The Rust tests cover zero budget, a truncated batch,
invalid or reordered replies, evaluator loss, timeout, and child cleanup.

## Run seed 1 first

```sh
target/release/fedot_pilot --python "$PILOT_PYTHON" \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
  --seed 1 --output "$PILOT_OUT/rust-1.json"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_pilot.py verify-run \
  --report "$PILOT_OUT/rust-1.json"
```

The report must show a Rust-generated offspring absent from the initial
population, its parent ID, and a completed FEDOT fit for the same ID. The
winner must be at least as good on validation as the best successful
starting individual. The winner's fresh fit uses 142 rows and its test
score uses 36 predictions. The verifier independently recalculates that
score and checks row ID isolation, winner selection and budget accounting.

## Compare the three seeds and repeat Rust seed 1

Use the same host, interpreter and source checkouts for all runs. The entry
points configure one CPU worker, one model thread and a separate FEDOT cache
directory per run. Finish the seed 1 run above before evaluating the other
seeds.

```sh
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_baseline.py --golem-root "$GOLEM_ROOT"
for seed in 2 3; do
  target/release/fedot_pilot --python "$PILOT_PYTHON" \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
    --seed "$seed" --output "$PILOT_OUT/rust-$seed.json"
done
for seed in 1 2 3; do
  "$PILOT_PYTHON" -B benchmarks/fedot_pilot/baseline.py \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
    --seed "$seed" --output "$PILOT_OUT/golem-$seed.json"
done
target/release/fedot_pilot --python "$PILOT_PYTHON" \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
  --seed 1 --output "$PILOT_OUT/rust-1-repeat.json"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_pilot.py compare \
  --runs "$PILOT_OUT" --output "$PILOT_OUT/comparison.md"
```

The comparison checks the manifests, accounts for all submissions,
compares the two normalized Rust seed 1 reports and summarizes per-seed
validation and test quality, work and timing. It retains unsuccessful
outcomes. Report any unequal fit counts or differences in search policy
with the measurements. The paired results describe this workload.

Run `cargo fmt --all --check`, `cargo test --locked --workspace` and
`cargo clippy --locked -p irongolem -p test-support -p irongolem-bench --all-targets -- -D warnings`
before marking the milestone complete. Report ignored legacy tests separately.

## Rerun on the frozen Dry Bean split

Use a new `PILOT_OUT` directory and the same pinned source checkouts and
interpreter. For the existing run, point `SPLIT_MANIFEST` at its saved
`frozen/split.json` and use the two partition files beside it. To prepare
another copy of that split, download the UCI archive and freeze it before
launching either driver. Keep the saved manifest and partition files together.
[UCI Dry Bean dataset](https://archive.ics.uci.edu/dataset/602/dry)

```sh
mkdir -p "$PILOT_OUT"
curl --fail --location --output "$PILOT_OUT/uci-dry-bean.zip" \
  https://archive.ics.uci.edu/static/public/602/dry+bean+dataset.zip
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/frozen_data.py \
  --dry-bean-archive "$PILOT_OUT/uci-dry-bean.zip" --output-dir "$PILOT_OUT/frozen"
SPLIT_MANIFEST="$PILOT_OUT/frozen/split.json"
cargo build --locked --release -p irongolem-bench --bin fedot_pilot
```

The preparation step keeps the first copy of each exact feature row,
stratifies by class with the original split seeds, and records the row IDs and
hashes. Both drivers load the development partition for search and final fit.
The scorer opens the separate test partition after that fit, and the verifier
checks the order against the recorded winner selection.

```sh
for seed in 1 2 3; do
  target/release/fedot_pilot --python "$PILOT_PYTHON" \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
    --split-manifest "$SPLIT_MANIFEST" --seed "$seed" --output "$PILOT_OUT/rust-$seed.json"
  "$PILOT_PYTHON" -B benchmarks/fedot_pilot/baseline.py \
    --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
    --split-manifest "$SPLIT_MANIFEST" --seed "$seed" --output "$PILOT_OUT/golem-$seed.json"
done
target/release/fedot_pilot --python "$PILOT_PYTHON" \
  --fedot-root "$FEDOT_ROOT" --golem-root "$GOLEM_ROOT" \
  --split-manifest "$SPLIT_MANIFEST" --seed 1 --output "$PILOT_OUT/rust-1-repeat.json"
"$PILOT_PYTHON" -B benchmarks/fedot_pilot/test_pilot.py compare \
  --split-manifest "$SPLIT_MANIFEST" --runs "$PILOT_OUT" --output "$PILOT_OUT/comparison.md"
```
