# Dataset and design decisions

## Provenance and freshness

Use UCI Parkinsons Telemonitoring for an acoustic workload and UCI WISDM
for a smartwatch activity workload. Both sources identify repeated
measurements by subject or participant and are absent from earlier
irongolem benchmark pins. Select the limited numeric widths and group
coverage before fitting. The planning replay used the original archives,
row assignments and class support. It produced no model or holdout scores.
[Parkinsons Telemonitoring source](https://doi.org/10.24432/C5ZS3N) ·
[WISDM source](https://doi.org/10.24432/C5HK59)

## Reproduce the pins

Download the filenames in the [source index](../../benchmarks/009-cv-quality-gate/data/sources.json) from
`source_url` in the leaf manifests. Verify the source index and exact
manifest, archive, consumed member and split SHA-256 values. Serialize
each split as sorted-key compact JSON followed by one newline, with
ascending canonical row IDs in each list. The four other validation lists
form each fold's fit rows. For both datasets, join source groups sharing
any exact model predictor vector using connected components labeled by
the smallest original group ID. Both pins have zero exact duplicates.

### Parkinsons Telemonitoring

1. Parse `parkinsons_updrs.data` in the official ZIP and number the CSV
   data records from zero. The group is integer `subject#`. Within each
   subject, sort by decimal `test_time`, then source row ID. From the `m`
   sorted records retain `k = min(36, m)` at positions
   `i × (m − 1) // max(1, k − 1)` for `i = 0..k−1`. Sort retained data
   records by source row ID and assign canonical IDs in that order.
2. Use the eight named acoustic measurements in
   `encoding.copy_columns_in_order`. Group, time, demographic fields
   and UPDRS scores stay outside the predictors. Map `motor_UPDRS` below
   20 to class 0, `[20, 30)` to class 1 and at least 30 to class 2. The
   source motor scores are interpolated. The bands define the benchmark
   target categories. [Official field definitions](https://archive.ics.uci.edu/dataset/189/parkinsons%2Btelemonitoring)
3. For each seed from 0 to 1023, order component IDs by SHA-256 of
   ASCII `irongolem-009-parkinsons-v1:{seed}:{component_id}`, then by
   numeric component ID. Assign the first nine to holdout, the next
   eight to reserve and the remaining 25 to search. Assign zero-based
   search positions to validation folds by position modulo five.
4. Retain assignments with at least two groups and 18 rows per class
   in each partition and at least one group and six rows per class
   in each validation fold. Among them minimize the sum of
   `(42 × role_class_rows − role_group_count × retained_class_rows)^2`
   across classes and the holdout, reserve and five validation lists.
   Break ties by seed. The 83 eligible assignments give winner 928,
   with imbalance score 8,606,232. This uses class counts from source
   preparation only. Every fold and corresponding fit set has all three
   classes. [Source manifest](../../benchmarks/009-cv-quality-gate/data/uci-parkinsons-telemonitoring-source.json) ·
   [Split assignment](../../benchmarks/009-cv-quality-gate/data/uci-parkinsons-telemonitoring-splits.json)

The cap retains 1,512 rows from 42 subjects. The highest band occurs in
two subjects in reserve and two in holdout. Report uncertainty at the
subject level.

### WISDM smartwatch accelerometer

1. Read the official ZIP's `activity_key.txt` and 50 smartwatch
   accelerometer ARFF members under `arff_files/watch/accel/`. The source
   includes 51 participant IDs overall. The derived watch-accelerometer
   panel has no ARFF member for participant 1614. Verify each participant
   against the ARFF `class` column. Target is `ACTIVITY`, mapped from
   A–F to 0–5 in order. [Publisher data description](https://archive.ics.uci.edu/ml/machine-learning-databases/00507/WISDM-dataset-description.pdf)
2. For each participant and retained activity, number nonblank `@data`
   rows from zero. From its `m` ordered source offsets keep
   `k = min(4, m)` at positions `i × (m − 1) // max(1, k − 1)` for
   `i = 0..k−1`. Skip an absent activity. Use `XAVG`, `YAVG`, `ZAVG`,
   `XSTANDDEV`, `YSTANDDEV` and `ZSTANDDEV` from the publisher's
   ten-second examples. Sort by participant and source offset to assign
   canonical row IDs. The source participant ID and activity are used
   for grouping and labeling.
3. Sort component IDs by SHA-256 of ASCII
   `irongolem-009-wisdm-v1:{component_id}`, then by numeric ID. Take the
   first ten groups for holdout, next ten for reserve and remaining
   30 for search. Zero-based search group position modulo five sets
   the validation fold. [Source manifest](../../benchmarks/009-cv-quality-gate/data/uci-wisdm-watch-source.json) ·
   [Split assignment](../../benchmarks/009-cv-quality-gate/data/uci-wisdm-watch-splits.json)

The fixture retains 1,188 rows. Participant 1616 has no B example,
and participant 1642 has no C or F example. Both participants belong
to the search set, and all validation folds contain every class. Reserve and
holdout each contain 40 rows per class.

## Replay verification and benchmark choices

Independent archive replay reproduced both split files byte for byte.
It verified source selection, predictor and row-mapping digests, group
disjointness and class coverage in every partition and every fit and
validation set. Both data recipes keep repeated measurements together
and extract bounded tabular matrices for the existing FEDOT catalogue.

Keep the 008 diversity-aware finalist rule and run one evaluator per
trial. Identical confirmed scores let the report attribute any difference
in selected graphs to the two winner rules. Use the predeclared
0.010 absolute CV margin and the existing weighted reserve F1. Whole-group
bootstrap draws preserve dependence among test rows while accounting for
variation across paired trials. [Specification](spec.md#paired-analysis)
