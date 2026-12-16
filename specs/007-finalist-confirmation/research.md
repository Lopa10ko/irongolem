# Data and protocol decisions for finalist confirmation

## Datasets and splits

The [source manifest](../../benchmarks/007-finalist-confirmation/data/sources.json) pins each ZIP and the
relevant member bytes by SHA-256. The [CMC split](../../benchmarks/007-finalist-confirmation/data/uci-cmc-splits.json)
and [Deterding split](../../benchmarks/007-finalist-confirmation/data/uci-deterding-vowel-splits.json) record sorted,
zero-based row IDs in their record member's original order. Each file
assigns every record to exactly one of search, reserved development or
holdout, plus one validation fold for every search row. The source
archives supplied 1,473 and 990 usable records. Both datasets are new
to this benchmark series. Both publishers license the data under
CC BY 4.0.

### Contraceptive Method Choice

Use `cmc.data` from Tjen-Sien Lim's UCI contribution. It contains survey
records and three choice categories. Convert labels 1, 2 and 3 to 0, 1
and 2. Keep the age, child count, ordinal and binary columns in their
original order. Replace nominal occupation in column 6 with four fixed
indicators for codes 1 through 4 at the same position. This gives
12 numeric predictors without fitting a transform on reserved data.
[UCI source and citation](https://doi.org/10.24432/C59W2D)

The raw data contain 96 repeated predictor groups, including 62 with
different target labels. Retain every record. Assign group ID equal to
the first source row with that exact nine-predictor tuple. Use
`StratifiedGroupKFold(n_splits=5, shuffle=True)` from scikit-learn 1.6.1.
Take validation fold 0 with seed 2301 as holdout, then validation fold 0
with seed 2302 on the remaining rows as reserved development. Apply
the same splitter with seed 2303 to the remaining search rows for
all five validation folds. Supply rows in source order at each step.
The holdout bootstrap samples whole predictor groups.

### Deterding Vowel Recognition

Use `vowel-context.data` from the Deterding, Niranjan and Robinson UCI
contribution. Keep acoustic columns 3–12 and class 0–10 from column 13.
Read column 0 as the publisher's train/test role and column 1 as speaker
ID. Column 2 is contextual metadata. All three metadata columns are
excluded from predictors. `vowel-context.names` documents the 15 real
speaker IDs. Every speaker contributed 66 rows with six observations
per class. [UCI source and citation](https://doi.org/10.24432/C58P4S)

Use the publisher's test speakers 8–14 for holdout. Reserve speakers
0 and 4, the first development speaker in each recorded sex category.
Use speaker groups `[1, 5]`, `[2]`, `[3]`, `[6]` and `[7]` in that
validation fold order. Each validation fold includes every class.
The holdout bootstrap samples seven speaker groups. Interpret its
intervals at that unit of replication.

## Protocol decisions

- Use the existing GOLEM and Rust policies. The last 30 seconds for
  the control policies extend their fifth search, preserving five
  launches. Retain the controls' 300-second checkpoints and the
  confirmation policy's provisional CV winner.
- Reuse the deadline supervisor on the same CPU host. Confirm cutoff
  handling with controlled timestamps. Rehearse cold startup and
  four on-time confirmation fits on separate data with the two
  workload shapes before accessing the benchmark reserve.
- The search audit and confirmation audit each gate their first trial.
  Confirmed results cannot feed back into later searches because the
  entire search phase and shortlist freeze precede reserved access.

Both index files reproduced byte for byte in the pinned environment.
The data checks are model-free. Live parity and confirmation timings
belong to implementation.
