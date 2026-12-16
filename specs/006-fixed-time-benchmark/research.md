# Data and deadline design decisions

## Data and partitions

The source archives provide two real multiclass tasks. ANN Thyroid
classifies patient records using six continuous source columns. White
Vinho Verde Wine Quality classifies sensory-rating bands from eleven
physicochemical measurements. The latter archive is separate from the
Wine recognition data used in the first pilot. Dataset selection and
partition checks used archive metadata, numeric columns and class
support. [ANN Thyroid source](https://doi.org/10.24432/C5D010) ·
[Wine Quality source](https://doi.org/10.24432/C56S3T)

| Dataset | Source rows | Exact duplicates removed | Held-out class counts | Test assignment |
| --- | ---: | ---: | --- | --- |
| ANN Thyroid | 7,200 | 138 | 73, 177, 3,156 | Original `ann-test.data`, after deduplication |
| White Wine Quality | 4,898 | 937 | 270, 358, 165 | Stratified by three rating bands |

- **ANN Thyroid.** Concatenate `ann-train.data` and `ann-test.data` in that
  order, with the documented source boundary at row 3,772. Use
  zero-based columns 0 and 16–20. Map source classes 1, 2 and 3 to
  0, 1 and 2. Leave the 15 binary columns outside the feature list.
  The six selected predictors have no exact vector shared across the
  official train/test boundary. The source files supply no subject IDs.
- **Wine Quality.** Use `winequality-white.csv` in source order. Predict
  class 0 for ratings up to 5, class 1 for a rating of 6, and class 2
  for ratings of 7 or more. The bands give every split enough examples
  while keeping the task ordinal at the source. The archive supplies
  no producer or batch ID.

Verify all archive and member hashes in [sources.json](../../benchmarks/006-fixed-time-benchmark/data/sources.json).
Remove an exact feature vector's later occurrences only when the original
labels match. Reject conflicting duplicates or a group that crosses the
official ANN Thyroid boundary. These archives passed both checks. In
the timed benchmark, resample the retained rows within class as test
units. The source metadata supports inference conditional on these
two splits.

### Reproduce the row and fold assignments

1. Enumerate nonempty source records from zero, omitting the wine header.
   After deduplication, retain source order. The `source_rows` array
   maps contiguous retained row indices to original source indices.
2. Use the official ANN Thyroid source boundary for test. For each wine
   class, sort retained rows by the SHA-256 digest of ASCII
   `wine-quality-white:holdout:42:{source_row}`. Break ties by source
   index. Assign the first `(class_count + 2) // 5` rows to test.
3. For each dataset and class, sort development rows by the digest of
   `{dataset}:fold:43:{source_row}` with the same tie-breaker. Place
   the row at class-local position `i` in fold `(i + class_id) % 5`.
   Use the other four folds as its fit rows.
4. Sort each retained row list. Serialize compact sorted-key JSON
   followed by one newline. Check the [ANN Thyroid assignment](../../benchmarks/006-fixed-time-benchmark/data/ann-thyroid-folds.json)
   and [Wine Quality assignment](../../benchmarks/006-fixed-time-benchmark/data/wine-quality-white-folds.json) byte
   for byte. Independently verify all rows, fit and validation class
   coverage, disjointness and the source boundary.

A separate parser rebuilt the first occurrences and assignments using
decimal comparisons. Its outputs matched the committed pins and the
existing fold membership validator. Both development partitions are
within previously evaluated row and predictor counts. Actual startup
and throughput are measured in the next stage.

## Timing decisions

Use one launch-to-cutoff monotonic clock to compare the configured
driver paths, including startup. The prior 300-fit audit found a maximum
recorded startup-plus-search sum of 46.20 s. The 60-second budget leaves
headroom on that evidence. Model calls are synchronous, so an external
process supervisor is needed to stop a blocking fit. A request timeout
alone cannot preserve the full observed prefix or enforce a deadline
that includes startup. [Prior workload timings](audit.md#what-the-existing-evidence-supports)

The fixed-fit Rust worker replies once per population batch. That can
delay a completed individual behind a later slow one. The timed
adapter uses singleton exchanges within the existing population
boundary so both drivers can record per-individual fitness as soon
as it is available. The benchmark includes the cost of those
exchanges and event recording. Native GOLEM continues to fit
in-process. [Rust evaluator exchange](../../benchmarks/fedot_pilot/main.rs) ·
[GOLEM native dispatcher](../../benchmarks/fedot_pilot/baseline.py)

The proposed 2.000-second process cleanup allowance is shared and is
verified with controlled processes on the target host before live
measurement. The 250 ms escalation allows an orderly exit and bounds
waiting for a driver that ignores SIGTERM. The scorer uses the
on-time event prefix, so shutdown never extends the search budget.
