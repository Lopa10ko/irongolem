# Implementation plan for finalist confirmation

**Branch** `main` · **Date** 2026-12-09 · [Specification](spec.md)

## Summary

Extend the fixed-time FEDOT pilot with five fresh searches per trial and
a separate confirmation stage for the proposed Rust policy. Run the
three policies over the same search folds and give each 330 seconds of
active wall time. Freeze all shortlists before opening reserved
development data. Freeze all choices across both datasets before
refitting and scoring the holdouts.

## Technical context

| Item | Pin or constraint |
| --- | --- |
| Datasets | UCI Contraceptive Method Choice and Deterding Vowel Recognition. [Archive hashes and split pins](../../benchmarks/007-finalist-confirmation/data/sources.json) |
| Host | One Apple M3 Pro host, arm64 macOS 26.6.2, one CPU evaluator worker and one model thread. Verify actual host and resource settings before timing. |
| Rust | Rust 1.85, release `fedot_pilot`, `Cargo.lock` and the `distinct-v1` search policy. Hash the integrated Rust binary and harness sources before measurements. |
| FEDOT | Revision `d1875e7a1ba49c94d13c51d97ec78829bf459ca8`, Python 3.10.18, NumPy 1.26.4, scikit-learn 1.6.1, model fitting seed 42. |
| GOLEM | Native GOLEM 0.5.0 at `2ee6d82b9e4846598020e39d5f052bef2669a7e7`. Use the search settings from [spec 006](../006-fixed-time-benchmark/plan.md). |
| Workload | The existing 1,110-graph catalogue, SHA-256 `bd0afb95942f9339d20b9603f7fb3e3520710ae6890ffc6b602f54f15baf5092`, six ordered starters, population six and fixed operation settings. |
| Output | Code under `benchmarks/fedot_pilot/`. Run evidence under `benchmarks/results/fedot-finalist-confirmation/`. Reserve and holdout data staged outside the suite and outside the source archive directory. |

## Constitution check

| Principle | Plan and verification |
| --- | --- |
| Behavior has a source | Use the existing [timed runner and fitting contract](../006-fixed-time-benchmark/contracts/timed-benchmark.md) and verify both pinned upstream checkouts. Exercise the 004–006 entry points in regression checks. |
| Rust owns graph search | The Rust optimizer owns proposal, selection and inheritance. Native GOLEM drives its control. FEDOT fits and scores the graphs in both paths. Confirmation and the schedule live in the benchmark harness. |
| Verify through normal entry points | Start with controlled clock and data access fixtures. Require cold confirmation rehearsal, live fold parity and first-trial replay before expanding their phases. |
| Match budget and resources | All three policies get 330 seconds per trial on the same host. Preserve per-stage elapsed work, fits, deadline interruptions and held-out quality. |
| Record evidence | Pin inputs, record phase gates and keep replayable artifacts for every scheduled window. [Data model](data-model.md) · [Contract](contracts/finalist-benchmark.md) |
| Use the glossary | Use the project's terms for graphs, individuals, fitness and selection. [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md) |

## Phase 0. Verify data pins and prepare partitions

| Dataset | Predictors | Classes | Search | Reserved | Holdout | Validation folds |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Contraceptive Method Choice | 12 | 3 | 948 | 234 | 291 | 192, 186, 182, 186, 202 |
| Deterding Vowel Recognition | 10 | 11 | 396 | 132 | 462 | 132, 66, 66, 66, 66 |

The [split recipe](research.md#datasets-and-splits) reproduced both
index files byte for byte. Keep identical predictor rows together for
the survey. Use the publisher's holdout boundary and keep all rows
from a speaker together for vowel recognition.

Add a 007 loader in `finalist_data.py`. Share partition writing and
verification with `frozen_data.py` and the CV manifest helpers in
`cv_data.py`. Write the search matrix as the CV loader's development
input for this profile. Keep the outer holdout and the reserved
development data in separate roots with separate access gates. The
manifest can identify partition row IDs without mounting their files.
Validate all three partitions, group boundaries, class support and
archive fingerprints before staging. The measured drivers and
preflight that uses measured search data get search files only.

## Phase 1. Match wall time and verify the search record

- Reuse `timed.py::supervise`, its append-only evidence and process group
  cleanup. Scope the extended duration, trial identity and seed checks in
  `main.rs`, `timed.rs`, `baseline.py` and `cv_data.py` to the 007
  profile. Preserve the old 60-second and fixed-fit paths. Compute a 60-second
  checkpoint from the fifth control run's continuous 90-second journal.
- Trials 1–10 use restart seeds `5 × (trial − 1) + restart`, where restart
  runs from 1 to 5. Use those same seeds for all three policies on both
  datasets. In each trial process CMC then Deterding. Start with the policy
  order confirmation Rust, current Rust, GOLEM and rotate it left by
  `(trial − 1 + dataset_index) mod 3`, using dataset indices 0 and 1.
  Run each policy's five windows in restart order with a fresh evaluator
  and cache per launch. One suite lock covers timed work and cleanup.
- Use one monotonic clock. A valid completion can land at the cutoff.
  Admission ends strictly before it. Retain the existing 250 ms grace
  before escalating cleanup and the 2.000 s maximum for group release.
  Keep scheduling pauses and cleanup elapsed separately. Unused time
  expires at the window boundary. A policy with a timing violation is
  ineligible for its affected paired comparisons.
- Run live parity and validate the six starter results as in spec 006
  using `cv_benchmark.py` and `test_cv_evaluator.py`. Exercise a starter,
  deep chain, independent branches and a shared ancestor through the
  Rust worker and direct FEDOT. Verify exact row IDs and labels, root
  matrix digests and pooled F1 within `1e-8`. Confirm the starter choices
  with both drivers. Timed searches evaluate their starters afresh.

## Phase 2. Freeze and confirm finalists

Use `finalist_benchmark.py` to assemble the suite schedule and verify
the run receipts. Use `finalist_confirmation.py` for shortlist
construction and reserved evaluation. A shortlist's elapsed
construction time is charged to its trial's 30 seconds. Supervise
construction within that allowance and persist a terminal outcome
even if it exhausts the allowance. Recover the provisional CV winner
from the five window winners without opening reserved data. Bind all
300 search records and all 20 shortlist outcomes before opening
either reserved partition.

Pass the exact remaining budget and the frozen shortlist to the
confirmation process. Reuse `Evaluator` and `DagExecution` to fit each
graph once on all search rows. Predict on reserved rows using their
features and source row IDs, then score weighted F1 from aligned
labels. Start with the best starter. Publish completed scores as they
arrive and apply the tie and fallback rules from the
[contract](contracts/finalist-benchmark.md). Restart order and submission
order determine the provisional CV winner even when confirmation is
unavailable.

## Phase 3. Score the frozen choices and compare

Share the cross-dataset scorer and verification in
`cv_benchmark.py`. For 007, refit frozen graphs on the union of search
and reserved development rows. Keep holdout features and labels behind
the separate receipt barriers. Carry verified test group IDs into
`paired_bounds` for both datasets. Extend the report to use one record
per trial for each policy. Show means and medians of paired differences
as well as marginal scores and counts. Count distinct graphs and
prediction vectors by union across restarts and keep confirmation fits
separate. Retain the provisional CV winner as a descriptive control.

## Acceptance order

1. Validate the split pins. Run controlled deadline and phase-barrier
   fixtures, real 60- and 90-second process fixtures, and a cold
   30-second rehearsal on separate data for each workload shape.
2. Stage both reserved filesets and holdouts outside the suite. Pass
   live search-fold parity on both datasets. Run and audit trial 1's
   five search windows for all three policies on both datasets
   (30 windows). Keep those records in the measured suite.
3. Run and audit the remaining 270 search windows. Freeze all 20
   shortlist outcomes. Only then run the first measured confirmation
   for each dataset and replay both before opening the rest of the
   confirmation schedule. This applies the first-trial gate to each
   phase while keeping reserved data sealed during every search.
4. Retain all 60 policy-trial outcomes, including any fallback or
   unavailable outcome. Freeze both starters, the effective winners and
   provisional CV winners. Refit and score both holdouts with the
   prescribed barriers. Independently replay counts and compute F1,
   paired means and medians, and the six adjusted intervals.

The full schedule allows 5 hours 30 minutes of measured work before
setup, cleanup and holdout scoring. See the
[validation commands](quickstart.md) and [tasks](tasks.md).
