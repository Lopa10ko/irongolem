# Dataset and design evidence

## Human Activity Recognition Using Smartphones

Use the publisher's 21 development subjects and nine test subjects.
A source row ID is its zero-based index in the concatenation of the
official `train` and `test` files, in that order. The test range is
7,352–10,298 inclusive. Keep original activity IDs 1–6 in source order
and map them to classes 0–5 by subtracting one. Subject ID comes from
`subject_train.txt` or `subject_test.txt`. [UCI dataset](https://doi.org/10.24432/C54S4K)

Source credit goes to Reyes-Ortiz, Anguita, Ghio, Oneto and Parra (2013).
UCI lists this release under CC BY 4.0.

Produce 12 float64 features per 128-sample window. In the order
`total_acc_x`, `total_acc_y`, `total_acc_z`, `body_gyro_x`,
`body_gyro_y`, `body_gyro_z`, append the mean and population standard
deviation (`ddof=0`) of each signal. These are row-local summaries of
the published inertial windows. They fix the feature definition without
fitting over the data and keep repeated fitting practical on one CPU
thread. Subject and activity IDs are separate from the features.

Generate `har-folds.json` with scikit-learn 1.6.1 using
`StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=43)` on
the development rows in source order. The group is subject ID.
Use the validation partitions in their emitted order and store each
partition in ascending source row order. [Grouped cross-validation](https://scikit-learn.org/1.6/modules/cross_validation.html)

| Partition | Subjects | Windows |
| --- | --- | ---: |
| Fold 1 | 1, 3, 5, 23 | 1,362 |
| Fold 2 | 16, 25, 26, 29 | 1,511 |
| Fold 3 | 6, 7, 8, 11, 30 | 1,613 |
| Fold 4 | 17, 19, 22, 27 | 1,425 |
| Fold 5 | 14, 15, 21, 28 | 1,441 |
| Test | 2, 4, 9, 10, 12, 13, 18, 20, 24 | 2,947 |

## Predict Students’ Dropout and Academic Success

Use the original headerless row index, starting at zero after the CSV
header. Parse `data.csv` using the semicolon delimiter and strip heading
whitespace. Select the 18 enrollment columns in the exact order listed
in [sources.json](../../benchmarks/004-cv-winner-selection/data/sources.json). Keep their published numeric codes.
Exclude semester results and administrative status fields whose timing
could depend on events after enrollment. Map `Dropout`, `Enrolled`
and `Graduate` to 0, 1 and 2. The UCI file describes records at one
institution and supplies no student or cohort grouping key. Use
student records as the test resampling unit and state that assumption
in the result. [UCI dataset](https://doi.org/10.24432/C5MC89)

Source credit goes to Realinho, Vieira Martins, Machado and Baptista
(2021). UCI lists this release under CC BY 4.0.

Freeze the test rows using `train_test_split(test_size=0.20,
random_state=42, stratify=targets)` on all 4,424 source row IDs.
Sort the remaining 3,539 source IDs. Generate the five validation
partitions with `StratifiedKFold(n_splits=5, shuffle=True,
random_state=43)` over those development rows, then map indices back
to source IDs. Record each validation list in ascending source order.

## Data-only verification

| Check | HAR | Student outcomes |
| --- | ---: | ---: |
| Source feature rows | 10,299 | 4,424 |
| Selected feature columns | 12 | 18 |
| Classes present in every fitting, validation and test partition | 6 | 3 |
| Exact duplicate feature vectors | 0 | 0 |
| Fold file SHA-256 | `1a57166c27aaa44bd6e43df5bc9c3b3ecc4c75fe5de2654b546ab37285e40fec` | `fc2f3235cfceae6cccbf0f9f73a3aff686e6aaa236ca429bb2413abd0edf0775` |

Both regenerations, with independent Python hash seeds, produced the
same assignment files byte for byte. The audit checked finite values,
exact row coverage, class support, and no HAR subject crossing a fold
or holdout boundary. The test partitions were used only to
verify source integrity, row assignments and class support during this
audit. There were no model fits or held-out model scores.

## Evaluation decisions

- **Use immutable fold lists.** Computing folds separately in the Rust and
  GOLEM paths could change the assignment and therefore the objective.
  The loaders check the saved assignments before any fold fit.
- **Pool out-of-fold predictions.** HAR fold sizes differ. Computing
  weighted F1 over all development rows gives the objective chosen in
  the spec, whereas averaging fold F1 values addresses a different
  weighting.
- **Keep both work counts.** Five reserved slots per submission enforce
  the budget when a fold fails. The actual root invocation count is the
  comparable fitting work. Report unknown counts after an interruption.
- **Keep test dependence in the interval.** Use the same sampled test
  units and paired seed indices for both drivers and every selected
  graph. HAR has nine independent test subjects. Its interval describes
  this sample of subjects, with all windows from each sampled subject
  included together.
