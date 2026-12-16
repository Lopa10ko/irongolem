# Implementation plan for diversity-aware shortlisting

**Branch** `main` · **Date** 2026-12-09 · [Specification](spec.md)

## Summary

Add an 008 profile to the finalist benchmark. Measure one set of five
60-second Rust searches per paired trial. Both shortlist rules use those
same frozen search records and have their own 30-second allowance. Run
current Rust and native GOLEM separately for 330 seconds each. Freeze
all 40 shortlists before reserve access and all 80 timed policy-trial
outcomes before holdout access.

## Technical context

| Item | Pin or constraint |
| --- | --- |
| Dataset order | `uci-emg-gestures`, `uci-mice-protein-expression`. Source index SHA-256 `5103e75ae7e3efe380f4f901f76cf657445b8d485e7ea160f332fd8d4e4ae8d0`. [Source and split pins](../../benchmarks/008-diversity-aware-shortlisting/data/sources.json) |
| Rust | Rust 1.85.0, locked release `fedot_pilot` and `distinct-v1`. Record the release binary, `Cargo.lock` and harness digests before timing. |
| FEDOT | `d1875e7a1ba49c94d13c51d97ec78829bf459ca8`, Python 3.10.18, NumPy 1.26.4, scikit-learn 1.6.1 and fitting seed 42. |
| GOLEM | Native 0.5.0 at `2ee6d82b9e4846598020e39d5f052bef2669a7e7`. Match its 007 search settings. |
| Graph workload | The 007 catalogue and six starters, population six, fixed model settings. Catalogue SHA-256 `bd0afb95942f9339d20b9603f7fb3e3520710ae6890ffc6b602f54f15baf5092`. |
| Resources | One Apple M3 Pro host, one evaluator worker and one model thread. Pin the actual host, OS and runtime before measurement. Start a fresh evaluator with an empty fit cache in each window. |
| Evidence | Suite at `benchmarks/results/fedot-diversity-shortlisting/`. Inputs, reserve and holdout files stay in disjoint external roots. |

## Constitution check

| Principle | Design and verification |
| --- | --- |
| Behavior has a source | Reuse the pinned FEDOT fitting contract and the 007 selection and timing rules. Scope the new shortlist criterion to the 008 profile. |
| Rust owns graph search | Rust drives both Rust search blocks. Native GOLEM drives its control. FEDOT fits and scores graphs. The experiment leaves the core library outside its scope. |
| Verify through normal entry points | Exercise cutoff, both live fold parity checks and trial 1 through the release pilot and native GOLEM entry points. |
| Match budget and resources | Compare four 330-second policy allowances. Count the shared block once in physical totals. Charge each shortlist's own computation before its confirmation launch. |
| Record evidence | Bind inputs, terminal journals, the starter receipts and all phase transitions. Recompute counts and weighted F1 in an independent replay. |
| Use the glossary | Use graph, objective, fitness, evaluation and selection as defined in the [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md). |

## Phase 0. Load and validate the pinned splits

| Dataset | Predictors | Classes | Search rows / groups | Reserve rows / groups | Holdout rows / groups | Validation fold rows |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| EMG Data for Gestures | 8 | 6 | 1,056 / 22 | 288 / 6 | 384 / 8 | 240, 240, 192, 192, 192 |
| Mice Protein Expression | 8 | 8 | 630 / 42 | 225 / 15 | 225 / 15 | 135, 120, 135, 120, 120 |

Implement the two parsers and split replay in
`benchmarks/fedot_pilot/diversity_data.py`. Use the 007 membership and
partition writers in `finalist_data.py` and `frozen_data.py`. The loader
checks the [source index](../../benchmarks/008-diversity-aware-shortlisting/data/sources.json), manifests, source bytes,
row assignments and group and class counts before staging. Replay the
[dataset recipes](research.md#reproduce-the-dataset-pins) from the
original sources. Reject changed inputs, a missed class or a group or
predictor duplicate crossing any partition or validation fold. Pass
canonical row IDs, encoded labels and whole groups to the existing
scorer fields.

## Phase 1. Measure the physical search schedule

Use `finalist_benchmark.py` for phase gates and `timed.py` for monotonic
supervision and replay. Add a profile-specific dataset and schedule
check in `cv_data.py`, `timed.py` and `timed.rs`. Update the existing
Rust and GOLEM launch paths to accept the 008 scope only for its
exact datasets, window budgets and seeds. Preserve 007 and fixed-fit
entry points and receipt layouts.

For trials 1–10, always iterate datasets in the order above. For trial
`t` and zero-based dataset position `d`, rotate the three physical
blocks `[shared, rust, golem]` left by `(t − 1 + d) mod 3`. For restart
`r` from 1 to 5 use seed `5 × (t − 1) + r` in every block. The shared
block uses 60 seconds each time. Both controls use 60 seconds through
restart 4 and 90 seconds on restart 5. Derive their fifth 60-second
checkpoint from the same journal.

The supervisor charges startup and accepts results through the
monotonic cutoff. Preserve partial and late work and make cleanup
visible. Release the process group before the next stage, with a
2.000-second maximum and escalation after 250 ms. Include search,
shortlist construction and confirmation in the same suite lock.

## Phase 2. Build both shortlists and confirm with separate clocks

Extend `finalist_confirmation.py` with the 008 rule. Reuse 007's row
alignment, rank, exact vector representatives, FEDOT execution and
confirmation winner rules. Compute the maximum minimum number of row
label disagreements within the ten-vector candidate pool. Restore CV
rank order before evaluation. Record ranks, chosen vectors and
pairwise disagreements for replay.

In each dataset and trial, both arm-specific shortlist inputs bind the
same five search-window digests and the same starter receipt. Store
arm-specific journals and receipts. Build all 40 shortlists before
passing any reserve path to confirmation. Order trials and datasets as
in search. Within each pair, start with `[existing, diversity]` when
`(t − 1 + d) mod 2` is zero and reverse it otherwise. Use this rule in
both phases. Each arm's confirmation deadline is 30 seconds minus only
its own charged shortlist time. Launch with a fresh process and record
skipped launches, fallback, partial work and failed evaluations.

## Phase 3. Freeze, score and report

In `finalist_benchmark.py`, bind each shortlist and confirmation to
its shared block and the completed phase receipts. Extend the `finalist_score.py` report
and reuse `cv_benchmark.py::score_frozen`, `verified_scores` and
`paired_bounds`. Refit frozen choices on search plus reserve. Do not
open either holdout's features until both refit records are terminal.
Do not open either holdout's labels until both prediction sets are
saved. Replay prediction row IDs and weighted F1 independently.

Report the four required paired comparisons using eight adjusted
intervals across both datasets. Show mean and median search and
confirmation counts, distinct vectors, paired holdout F1, disagreement
and starter selection. Use equal-size fully scored shortlist pairs for
the main reserve diversity comparison and report incomplete slot
counts on every trial. Count physical work once in suite totals and
include the common work in both policy budgets.

## Acceptance order

1. Reconstruct the two split pins and stage them. Prove 60s, 90s and
   30s cutoff and cleanup using real process fixtures. Confirm four
   graphs cold on synthetic data in the two pinned shapes. Then pass
   live direct FEDOT parity for both datasets, including all six
   starters, exact row IDs, labels and root matrix digests, and pooled
   F1 within `1e-8`.
2. Run and independently audit 30 physical search windows for trial 1.
   Verify both datasets before starting 270 remaining windows. Replay
   all 300 windows and freeze 40 shortlist outcomes.
3. Run and audit all four trial 1 arm confirmations before the other
   36. Verify that each arm used its own remaining allowance, group
   release and reserve values. Then freeze all 80 policy-trial outcomes,
   the 20 provisional CV winners and both best starters.
4. Open holdouts only through the refit and prediction barriers.
   Recompute F1, counts, paired differences, intervals and decisions.
   Keep the selection and audit receipts next to the report.

The full suite has 5 hours 40 minutes of physical allocation and
7 hours 20 minutes of policy allowance. See the [tasks](tasks.md),
[record model](data-model.md), [stage contract](contracts/benchmark.md)
and [validation commands](quickstart.md).
