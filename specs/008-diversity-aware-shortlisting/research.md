# Dataset and design decisions

## Provenance and freshness

Use UCI EMG Data for Gestures and UCI Mice Protein Expression. The
first benchmark classifies gestures from eight sensor features. The
second classifies experimental conditions from eight expression
measurements. These dataset identities do not appear in the earlier
irongolem benchmark pins. UCI Human Activity Recognition Using
Smartphones was previously used in [benchmark 004](../004-cv-winner-selection/plan.md).
Select sources by group structure, class coverage and workload size.
The planning audit performed no model fits or holdout scoring.
[UCI EMG dataset](https://doi.org/10.24432/C5ZP5C) ·
[UCI Mice dataset](https://doi.org/10.24432/C50S3Z)

## Reproduce the dataset pins

Download the filenames in the [source index](../../benchmarks/008-diversity-aware-shortlisting/data/sources.json) from
the primary URLs in their manifests. Verify the SHA-256 of both
manifests, primary files, consumed EMG members and split files.
Serialize both split assignments as sorted-key compact JSON followed
by one newline. Arrays list ascending canonical row IDs. The five
validation lists partition the search rows. The fit rows for each fold
are the other four validation lists.

### UCI EMG Data for Gestures

Use the 72 `*_raw_data_*.txt` members from the official ZIP and verify
their hashes. The participant directory is the group. Ignore the
header, number data lines from zero, and remove only the specified
unlabelled trailing row at offset 79764 from participant 34's first
recording. Reject other malformed rows. Use original classes 1–6, map
by subtracting one, and give unlabelled rows and the optional seventh
gesture no windows. [EMG source manifest](../../benchmarks/008-diversity-aware-shortlisting/data/uci-emg-gestures-source.json) ·
[EMG split assignment](../../benchmarks/008-diversity-aware-shortlisting/data/uci-emg-gestures-splits.json)

1. Take consecutive, non-overlapping 64-row windows within each maximal
   run of a retained source label. Discard a run's shorter remainder.
   For each recording and class, sort its `M` eligible window start
   offsets. If `M > 0`, retain offsets at positions
   `j × (M − 1) // max(1, K − 1)` for `j = 0..K−1` and `K = min(4, M)`.
2. Multiply each of the eight sensor values by 100,000 and verify its
   exact integer value. Each predictor is the sum of absolute scaled
   values in a window divided by 64. Use no other columns as predictors.
   Sort windows by member path, then start offset. The row ID is the
   zero-based position in this ordering.
3. Merge participant groups joined by identical encoded predictor
   vectors, label each component by the smallest participant ID and
   sort components by the SHA-256 digest of ASCII
   `uci-emg-gestures:groups:008:42:{component_id}`, then by integer ID.
   In this source each participant is a separate component. Take the
   first eight components for holdout, the next six for reserve and
   the remaining 22 for search. In the search list, zero-based position
   `i` maps to validation fold `i mod 5`.
4. To check the EMG row mapping and encoding, hash compact sorted-key
   JSON plus a newline for two arrays in row order. The first is
   `[member_path, window_start_offset]` per row. The second is
   `[component_id, class_id, eight_integer_absolute_sums]` per row.
   Compare the hashes to `row_map_sha256` and
   `predictor_target_group_sha256`.

This produces 1,728 rows and 36 participant groups. Each participant
has 48 rows and all six classes. Windows use known label boundaries
for this classification workload. They do not model free-running
gesture segmentation. [UCI source](https://doi.org/10.24432/C5ZP5C)

### UCI Mice Protein Expression

Parse the official CSV in file order. Retain the eight numeric columns
named in `encoding.copy_columns_in_order`. This fixed contiguous panel
uses zero-based CSV columns 44–51, which are complete on all rows.
Use `MouseID` for grouping by taking the prefix before its final
underscore. Give each mouse an integer group code equal to its first
CSV row ID. Use the `class` target and pinned 0–7 map. Exclude the mouse
identifier and the genotype, treatment and behavior fields from model
inputs. The planning audit matched the selected cells, row IDs and
labels against the archive workbook on every row. The benchmark loader
uses the pinned CSV. [Mice source manifest](../../benchmarks/008-diversity-aware-shortlisting/data/uci-mice-protein-expression-source.json) ·
[Mice split assignment](../../benchmarks/008-diversity-aware-shortlisting/data/uci-mice-protein-expression-splits.json)

1. Compare exact predictor vectors across groups and verify the pin of
   zero duplicates. Each mouse contributes 15 measurements in one
   class. Retain original zero-based CSV row IDs after the header.
2. Within each source class, order mouse prefixes by SHA-256 of ASCII
   `irongolem-008-mice-v1:{source_class}:{mouse_prefix}`, then by prefix.
   For `n` mice in a class, send the first `k = min(2, (n − 5) // 2)`
   mice to holdout and the next `k` to reserve. Keep the rest for search.
3. Send a mouse at zero-based search position `i` within class `c` to
   validation fold `(i + c) mod 5`, with `c` the pinned class code.

Each mice partition and fold has all eight classes. The rarest class
has one mouse in reserve and one in holdout. Report the resulting
uncertainty at mouse level. [UCI source](https://doi.org/10.24432/C50S3Z)

An independent replay rebuilt both split files byte for byte from the
primary downloads. It verified the EMG source offsets and predictor
encoding, group and class counts, all five fit and validation sets and
the absence of duplicate predictor vectors in either workload.

## Budget and isolation decisions

Both shortlist rules consume the same completed search prefix. This
holds the available graphs fixed even if process timing varies from
one run to another. Each arm still has an independent launch and
confirmation clock. No fit cache or unused allowance is transferred.
Use the 007 controls, confirmation selection, CV-ranked evaluation
order and cutoff behavior. Prior audit (`benchmarks/results/fedot-finalist-confirmation/finalist-choice-audit.md`)

Treat the grouped holdouts as independent of search and confirmation.
Source parsing and split verification occur before any benchmark
fitting, with no measured-stage access to the primary sources. Open
measured holdout data only through the existing two-dataset scorer
barriers. Resample whole participants or mice when reporting intervals.
