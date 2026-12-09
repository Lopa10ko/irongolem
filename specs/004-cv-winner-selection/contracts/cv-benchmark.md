# Cross-validation benchmark interface

## Preparation and search

The CV controller prepares a suite with `har/` and `students/`.
Each dataset contains `development/split.json`,
`development/development.npz` and the exact `development/folds.json`
from the pin. The separately sealed files are `test-features.npz` and
`test-labels.npz`. Only the latter carries HAR test subject IDs.

A Rust or GOLEM search accepts the existing branching catalogue and split
arguments plus `--cv-folds PATH`. CV requires the pinned catalogue and
development-only split. The Rust `--verify-cv-batch` mode invokes the
same worker on the fixed parity graphs. Search receives no suite holdout
path. Single-split invocations keep their current envelopes and output.

Keep the current JSON request IDs, six-individual limit and 1 MiB frame.
The ready manifest binds the CV profile, data and catalogue fingerprints,
and exact fold memberships. For each admitted individual reserve all five
fold slots before sending or dispatching it. Use the shared fitness or
error convention. A CV outcome returns five ordered slot records with
status, fitting and scoring row fingerprints, durations, node fit count,
root invocation flag and, on success, labels ordered by the pinned
validation row IDs. Reuse the fixed fold memberships in the manifest
instead of repeating row IDs in every reply. Validate lengths, class
ranges, fold order and row coverage before using fitness. Carry lineage
and individual IDs in the terminal report.

For row fingerprints, hash the UTF-8 compact JSON array of source row IDs
in ascending order without a trailing newline. Hash the entire saved
fold file as published, including its trailing newline.

Known unexecuted slots are `skipped`. Unknown in-flight work after a lost
response is `interrupted` with a null invocation flag. Charge all reserved
slots and do not retry an individual. A confirmed root invocation counts
even if fitting raises an error. A rejected pre-submission graph has no
slots. Match driver acceptance on both charged and confirmed actual work.

## Freeze, score and compare

The controller's `freeze --suite` command requires exactly 40 terminal
records under `{har,students}/runs/{rust,golem}-{seed}.json`. It verifies
all input and row fingerprints, reconciles five slots per submitted ID,
and recomputes the starter and each selected winner. A failed or
inconsistent starter produces an unavailable dataset outcome. Persist
`selection.json` and a separate SHA-256 receipt, including every raw run
digest and all planned inputs.

Only `score --suite ... --seal-root ...` receives test paths. It checks
the suite receipt, both input manifests and all raw run digests before
opening or hashing any test file. Refit the distinct frozen graphs per
dataset on development. Record all terminal refit outcomes before reading
either feature file. Save all predictions and prediction failures for
both datasets before reading either label file. A dataset without a
shared starter remains unavailable for comparison. Keep per-graph
errors and chronological records with the original frozen choices.

`compare --suite` rechecks the receipt, predictions and phase order.
Report the common slot checkpoints with actual root invocations, full
paired eligibility and the per-seed F1 differences. Use the same seed
and test-unit draws across both drivers, all frozen winners and the
starter within each dataset. Reset NumPy's default generator with seed
104729 per dataset. Draw seeds before test units in each replicate,
with seeds and input units in ascending order. Use the linear 0.0125
quantile of the 10,000 replicate means as each lower bound. Report
`reliable` for a driver only when both full endpoints are available and
both bounds exceed zero.
