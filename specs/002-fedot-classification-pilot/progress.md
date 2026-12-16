# FEDOT classification pilot progress

- **Stage** Converged. All ten tasks passed on the working diff. The live Rust seed 1 acceptance check passed before the paired comparison.
- **Baseline** `feat/port-golem-optimiser` at `83c8ded` with the local
  first-milestone Rust search and tests. The exact Python pins are in
  [spec.md](spec.md).
- **Assignments** The orchestrator owns T001–T007, T009, T010 and integration.
  The authorized Sol / high subagent implemented the GOLEM baseline in T008.
- **Run records** `benchmarks/results/fedot-classification-pilot/` in this
  checkout, ignored by Git.

## Integrated checkpoints

| Tasks | Evidence |
| --- | --- |
| T001–T002 | Five pinned Python evaluator tests passed, including source verification, 106/36/36 split, graph restoration, and staged failures. |
| T003 | Sixteen Rust bounded-search tests passed. This includes operation-group mutation, accounting on interruption, zero attempts, and partial batches. |
| T004–T006 | Rust transport tests passed. The first release run, `rust-1-first.json`, recorded 12 successes in 12 attempts over 5 evolution steps. Rust offspring 2, from parent 1, was `normalization → logit`. Its FEDOT validation F1 was 1.0. Independent rescoring verified held-out F1 of 1.0 from 36 predictions after a fresh fit on 142 rows. |
| T007 | All four fixed graphs round-tripped through the live Rust worker and matched direct FEDOT labels and F1. The mixed batch recorded both the preprocessor-root rejection and the forced fit failure. A fake child exercised reordered, missing, duplicate, invalid and unsolicited replies. |
| T008 | Six tests against GOLEM 0.5.0 passed, including a partial batch, an interrupted dispatcher, and a failed UID presented again. See `golem-budget-tests.log`. |
| T009 | All six paired runs and the Rust seed 1 repeat passed. Each run completed 12 fits in 5 steps and reached validation and test F1 of 1.0. The repeat matched graph order, fitness, counts and winner. See `comparison.md` and the linked run records. |
| T010 | Formatting, strict Clippy and the serial workspace suite passed. The suite recorded 178 passes and 17 ignored legacy tests. A parallel rerun reproduced the previously recorded `test_minimal_valid_evals` flake. See `cargo-test.log`, `cargo-clippy.log` and `cargo-test-parallel-flake.log`. Both Python reference checkouts and the glossary passed the final integrity check. |

The convergence check covered eight functional requirements and all four
success criteria. The [tasks](tasks.md) map each to its evidence.
[Verification commands](quickstart.md) reproduce the checks.

## Held-out label audit

The seed 1 audit checked the row IDs and target inputs at each of FEDOT's 26 fit
calls and 26 prediction calls. Both operations fit on training rows during
search and on train plus validation during final refit. Both operations
received features and row IDs during prediction. After split setup and
fingerprinting, the test labels were read once, after the final predictions.

Changing all 36 test labels after split creation preserved the Rust
optimization history, winner and all 36 test predictions. Weighted test F1
changed from 1.0 to 0.0. An independent scikit-learn
`MinMaxScaler → LogisticRegression` pipeline fit on the 142 development rows
matched all 36 original FEDOT predictions. The development and test sets had
zero exact duplicate feature rows.

The same test split was reused across search seeds and scored once in the
[planning smoke check](research.md#fedot-fitting-and-scoring). The result is
acceptance evidence for this workload. Audit artifacts are in
`benchmarks/results/fedot-classification-pilot/leakage-audit/`.

## Dry Bean rerun

The rerun used UCI Dry Bean. Preparation retained the first row in each set
of exact feature duplicates, removing 68 rows before splitting. The frozen
split recorded 8,125 training, 2,709 validation, and 2,709 test rows from
13,543 retained rows, with all seven classes in each partition.
[UCI Dry Bean dataset](https://archive.ics.uci.edu/dataset/602/dry)

Rust and GOLEM used the same FEDOT pin and one CPU evaluation worker. Each
driver completed 12 fits and five evolution steps in each of the three paired
seeds. All runs selected `scaling → logit` from the initial population, with
validation weighted F1 of 0.927449 and test weighted F1 of 0.919290. The Rust
seed 1 repeat reproduced the optimization history and winner.

The verifier checked the saved split hash, search start, winner selection,
and test-file opening in order for all seven runs, and independently
rescored the test predictions. The evaluator's development-only test also
passed with the test file absent. The manifest, per-run reports, timing
comparison and verification logs are in `benchmarks/results/fedot-dry-bean-pilot/`.
[Reproduction commands](quickstart.md#rerun-on-the-frozen-dry-bean-split)

The pilot's Rust tests, Python evaluator and GOLEM budget tests, formatting,
and strict Clippy passed. The workspace suite reproduced the previously
recorded `test_minimal_valid_evals` flake. That test passed in isolation.
