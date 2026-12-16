# Acceptance commands

Use the pinned Python evaluator and reference checkouts, and a release
`fedot_pilot` binary. Resolve the scratch directory with `pwd -P` if
the system temporary path is a symlink.

```sh
runner=benchmarks/fedot_pilot/finalist_benchmark.py
pins=benchmarks/011-cross-restart-cache/data
suite=benchmarks/results/fedot-cross-restart-cache

"$python" -B "$runner" prepare --suite "$suite" --pins "$pins" \
  --source-dir "$sources" --rust-binary target/release/fedot_pilot \
  --reserve-root "$reserve" --holdout-root "$holdout"
chmod 000 "$holdout"
```

Run the release cutoff fixtures before the measured trials. Then verify
live fold parity and the six starters per dataset with the same binary and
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
