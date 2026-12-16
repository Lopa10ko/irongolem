# Reproduce the Rust checks and the matched pair

The library checks run without FEDOT or Python.

```sh
cargo test --locked -p irongolem --doc
cargo test --locked -p irongolem-tests --test unit bounded_search
cargo test --locked -p irongolem-tests --test unit parallel_dispatch_reuses
```

For the measured suite, set `python`, `fedot`, `golem` and `sources`
to the pinned Python interpreter, reference roots from the [011 plan](../011-cross-restart-cache/plan.md)
and original UCI archive directory. Set `reserve`, `holdout`, and
`seal_log` to new absolute paths outside the suite. Use a fresh output
directory for any rerun. No holdout scoring step is permitted.

```sh
cargo build --locked --release -p irongolem-bench --bin fedot_pilot
"$python" -B benchmarks/fedot_pilot/test_cross_restart_data.py --source-dir "$sources"
"$python" -B benchmarks/fedot_pilot/test_timed.py --process-fixtures \
  --rust-binary "$PWD/target/release/fedot_pilot" --window-seconds 60
```

Resolve the scratch directory with `pwd -P` if the system temporary path
is a symlink. The permission checks below use macOS `stat`.

```sh
runner=benchmarks/fedot_pilot/finalist_benchmark.py
pins=benchmarks/012-core-evaluation-cache/data
suite=benchmarks/results/fedot-core-evaluation-cache

"$python" -B "$runner" prepare --suite "$suite" --pins "$pins" \
  --source-dir "$sources" --rust-binary target/release/fedot_pilot \
  --reserve-root "$reserve" --holdout-root "$holdout"
chmod 000 "$holdout"
```

Verify live fold parity and the six starters per dataset with the same binary and
pinned evaluator that both arms will use. After staging, pass the reserve
path only to confirmation and keep the holdout path outside the workers.

```sh
for dataset in uci-parkinsons-replicated uci-anuran-calls; do
  work="$suite/$dataset"
  target/release/fedot_pilot --python "$python" --fedot-root "$fedot" --golem-root "$golem" \
    --split-manifest "$work/development/split.json" --cv-folds "$work/development/folds.json" \
    --branching-catalogue "$suite/graph-catalogue.json" --verify-cv-batch --output "$work/cv-parity.json"
  "$python" -B benchmarks/fedot_pilot/cv_benchmark.py verify-parity --development "$work/development" \
    --fedot-root "$fedot" --golem-root "$golem" --report "$work/cv-parity.json"
done
stat -f '%Sp %N' "$holdout" > "$seal_log"
```

```sh
"$python" -B "$runner" search --suite "$suite" --pins "$pins" --trial 1 \
  --rust-binary target/release/fedot_pilot --fedot-root "$fedot" --golem-root "$golem"
"$python" -B "$runner" audit-search --suite "$suite" --pins "$pins" --through-trial 1
"$python" -B "$runner" freeze-shortlists --suite "$suite" --pins "$pins"
"$python" -B "$runner" confirm --suite "$suite" --pins "$pins" --trial 1 \
  --reserve-root "$reserve" --fedot-root "$fedot" --golem-root "$golem"
"$python" -B "$runner" audit-confirm --suite "$suite" --pins "$pins" --through-trial 1
"$python" -B "$runner" freeze --suite "$suite" --pins "$pins"
"$python" -B "$runner" compare --suite "$suite" --pins "$pins"
```

After comparison, append the seal mode and run the independent replay.
The replay uses directory permissions, receipt hashes, search journals and
reserve predictions.

```sh
stat -f '%Sp %N' "$holdout" >> "$seal_log"
"$python" -B benchmarks/fedot_pilot/test_cross_restart_live.py --suite "$suite" \
  --holdout-root "$holdout" --seal-log "$seal_log"
```
