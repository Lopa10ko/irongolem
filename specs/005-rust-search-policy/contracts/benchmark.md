# Benchmark contract

- `cv_benchmark.py prepare --source-dir DIR --pins DIR --suite DIR --rust-binary PATH`
  accepts the two pinned archives as `uci-vertebral.zip` and `uci-waveform.zip`.
  Verify the allowlisted source and index files and the release binary.
  Materialize development files, separate test feature and label files,
  and a policy pin with `rust_binary_sha256` before the first fit.
  This mode applies to the distinct-policy suite. The existing CV pin
  set continues to select its existing workflow.
- `fedot_pilot --search-policy distinct-v1` selects the opt-in Rust
  policy and requires the pinned CV suite. The other driver uses the native
  GOLEM CLI with the same fold and catalogue arguments. Each completed
  result uses the existing run record with suite policy digest, driver
  policy, seed, terminal reason, lineage, ordered folds and timings.
  Include distinct dispatch and filtered edit counts for Rust.
- `freeze --suite DIR --pins DIR` validates the forty scheduled records
  and the source, workload and policy fingerprints. Use the existing
  pooled weighted F1 and earliest exact tie rules. Accept the shared
  starter when its selection agrees and starter scores are within
  `1e-8`. Digest every record and write a single immutable suite receipt.
- `score --suite DIR --pins DIR --seal-root DIR --fedot-root PATH --golem-root PATH`
  validates the receipt before test access. Refit each distinct chosen
  graph on the full development partition for its dataset. Record
  exhausted or failed choices and refits with their causes. Finish
  both refit records before either feature read, then save predictions
  for both datasets before either label read. Retain the frozen choices
  through every failure.
- `compare --suite DIR --pins DIR` recomputes weighted F1 from the saved
  predictions and checks the receipt and phase order. Show both
  per-seed contrasts, paired eligibility and descriptive ties within
  `1e-8`. For a full eligible cohort use 10,000 bootstrap replicates,
  seed 104729, paired seed resampling and common class-stratified test
  row resampling. Use the linear 1.25th percentile for each lower bound.
  The joint decision requires all four bounds above zero and ten
  complete pairs on each dataset.

A kit-generated or manually assembled record with a conflicting digest,
lineage or fit ledger fails validation. A valid terminal failure stays
in the schedule and carries an explicit ineligibility reason. Preserve the
eligible effects and incomplete cohort counts in the report.
