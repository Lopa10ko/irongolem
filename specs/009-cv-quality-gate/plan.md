# Implementation plan for the CV quality gate

**Branch** `main` · **Date** 2026-12-10 · [Specification](spec.md)

## Summary

Add a paired comparison to the finalist benchmark. Each trial runs five
60-second Rust searches and spends up to 30 seconds building and fitting
one 008 diversity-aware shortlist. Both selection rules replay the same
scores. The new rule applies the fixed 0.010 CV margin at selection. Freeze
all 20 shortlists before reserve reads and all 40 decisions before
holdout access.

## Technical context

| Item | Pin or constraint |
| --- | --- |
| Dataset order | `uci-parkinsons-telemonitoring`, then `uci-wisdm-watch`. Source index SHA-256 `b8e77864e0f69a3f9bec0c7d35d8740ea8cb78790421549f92408ecb7c7d0b17`. [Source and split pins](../../benchmarks/009-cv-quality-gate/data/sources.json) |
| Rust | Rust 1.85.0, locked release `fedot_pilot` and `distinct-v1`. Record the release binary, `Cargo.lock` and harness digests before measurement. |
| Python and FEDOT | Python 3.10.18, NumPy 1.26.4, scikit-learn 1.6.1 and FEDOT `d1875e7a1ba49c94d13c51d97ec78829bf459ca8`. Fitting seed 42. |
| GOLEM dependency | 0.5.0 at `2ee6d82b9e4846598020e39d5f052bef2669a7e7`, used by the pinned FEDOT runtime and direct parity path. |
| Workload | The 008 catalogue, six ordered starters and population six. Catalogue SHA-256 `bd0afb95942f9339d20b9603f7fb3e3520710ae6890ffc6b602f54f15baf5092`. |
| Resources | One Apple M3 Pro host, one CPU evaluator worker and one model thread. Pin actual host, OS and runtime before launching measured work. |
| Evidence | Suite at `benchmarks/results/fedot-cv-quality-gate/`. Store data sources, reserve and holdout files in separate external roots. |

## Constitution check

| Principle | Design and verification |
| --- | --- |
| Behavior has a source | Reuse the pinned FEDOT fitting contract and the 008 shortlist and cutoff rules. Reproduce the 008 reserve winner on identical saved scores. |
| Rust owns graph search | Rust drives every timed search. FEDOT fits and scores graphs. The gate runs in the benchmark selection replay. |
| Verify through normal entry points | Use live cutoff, both direct FEDOT parity checks and trial 1 through the release pilot. Cover the exact margin and shared-fit identity in focused fixtures. |
| Match budget and resources | The two selectors reference a single physical 330-second allowance and shared fit ledger per trial. Track both the physical and attributed totals. |
| Record evidence | Bind data and runtime pins, every terminal journal and both data access phases. Independently replay the counts, selections and scores. |
| Use the glossary | Use search, graph, fitness and evaluation as defined in the [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md). |

## Phase 0. Reconstruct the frozen datasets

| Dataset | Predictors | Classes | Search rows / groups | Reserve rows / groups | Holdout rows / groups | Validation fold rows |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Parkinsons Telemonitoring | 8 | 3 | 900 / 25 | 288 / 8 | 324 / 9 | 180, 180, 180, 180, 180 |
| WISDM smartwatch accelerometer | 6 | 6 | 708 / 30 | 240 / 10 | 240 / 10 | 144, 144, 132, 144, 144 |

Implement both format parsers in `benchmarks/fedot_pilot/quality_gate_data.py`.
Reuse `diversity_data.py::effective_groups`,
`finalist_data.py::validate_assignment` and
`frozen_data.py::write_sealed_split`. The 009 loader checks the source
index and both leaf hashes before reading the downloads. Reconstruct
canonical model rows, groups, labels and fold lists and compare them to the
[verified pins](research.md#reproduce-the-pins). Stage search bundles,
reserve bundles, and separate holdout features and labels. Keep raw source
paths outside the measured stages.

## Phase 1. Run one search block and one confirmation per trial

Register `cv_quality_gate` in `cv_data.py`. Store the `"0.010"` margin in
the hashed policy. Extend the profile checks in `timed.py`, `timed.rs`,
`main.rs` and `worker.py` so the only accepted 009 timed identity is a
60-second Rust window in the `shared` block. Retain the prior profile
contracts. Reuse `finalist_benchmark.py` for gate and stage commands and
its suite lock, terminal clocks and replay.

Process trials 1–10 in ascending order, with the fixed dataset order
above. For restart `r` from 1 to 5 use the seed `5 × (trial − 1) + r`.
Keep the restarts serial and start a fresh Rust optimizer and FEDOT worker
for each. Use the best starter from the live six-starter receipt. Reuse
`finalist_confirmation.py::shortlist` in its 008 diversity mode. Store one
shortlist and one confirmation journal per dataset and trial. Both rules
must reference the same evidence, including the provisional CV fallback.

Deduct charged shortlist time from the 30-second confirmation grant and
record when each process releases resources. Escalate after 250 ms when
needed and require release within 2.000 seconds. A timeout preserves valid
on-time results and terminal unfinished work. Emit reserve reads only after
all 20 shortlist outcomes are frozen. Confirm the starter first and then
the chosen challengers in their original CV rank order.

## Phase 2. Replay both rules and freeze the results

Add the gated selector to `finalist_confirmation.py` alongside the existing
reserve-only replay. Convert canonical serialized F1 values to decimal for
the CV threshold and strict reserve comparison. Use the unrounded score
values, reversing the stored fitness sign before comparison. The gate
accepts CV F1 at `starter_cv − 0.010` and rejects a value below it. A
challenger must also strictly beat the starter's reserve F1. Match the
008 exact reserve tie order and the shared fallback when starter reserve
F1 is unavailable. Verify frozen CV provenance before either rule can
produce a valid decision.

In `finalist_benchmark.py`, bind both decisions, the margin, and the same
confirmation digest for every pair. Derive and freeze the per-dataset set
of distinct graphs selected by either rule and the best starter. Use
`cv_benchmark.py::score_frozen` and `verified_scores` to keep refits,
feature reads, persisted predictions and label reads in order. Retain the
original winner if refit or scoring fails.

## Phase 3. Compare results and replay acceptance

Reuse the weighted F1 and `paired_bounds` helpers in `cv_benchmark.py`
with two primary contrasts in the adjusted family. Extend
`finalist_score.py` with the gated-versus-reserve-only analysis and the
starter reference. Report which reserve winners the gate rejects, which
graphs it promotes instead, unavailable outcomes, and the paired mean
and median holdout F1 change. Attribute the 330-second allowance to both
rules. Count physical searches and confirmation work once in suite totals.

1. Verify the frozen pins, all data and score-phase fixtures, and live 60s
   and 30s cutoff behavior. Rehearse four cold fits for each pinned shape
   on synthetic data. Pass both live parity checks with exact row IDs,
   labels, root feature-matrix digests and pooled F1 within `1e-8`.
2. Run and independently audit both first search trials, totaling ten
   windows, before running the remaining 90. Replay all 100 windows.
   Freeze all 20 shortlist outcomes before reading either reserve bundle.
3. Run and audit the two trial 1 confirmations before the remaining 18.
   Verify each pair of decisions has the same five search records and
   one confirmation ledger. Freeze all 40 decisions and both starters.
4. Open holdouts only through the refit and prediction barriers.
   Independently recompute holdout F1, timing and evaluation counts,
   gate decisions, paired statistics and both adjusted intervals.

The full suite has an allowance of 1 hour 50 minutes of physical timed
work and 3 hours 40 minutes of attributed policy time. See the [tasks](tasks.md),
[record model](data-model.md), [stage contract](contracts/benchmark.md) and
[acceptance commands](quickstart.md).
