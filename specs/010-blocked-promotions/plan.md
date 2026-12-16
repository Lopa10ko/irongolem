# Implementation plan for blocked promotions

**Branch** `main` · **Date** 2026-12-10 · [Specification](spec.md)

## Summary

Extend the 009 finalist benchmark with one shared substitute slot. In
each paired trial Rust runs five 60-second searches. The shortlist
and FEDOT reserve evaluation share the final 30 seconds. Both
selectors replay the same fits with the fixed 0.010 CV margin. Freeze
their decisions and report reserve outcomes with both holdouts sealed.

## Technical context

| Item | Pin or constraint |
| --- | --- |
| Dataset order | `uci-movement-aal`, then `uci-uji-pen-characters-v2`. Index SHA-256 `d09f3d9455b3d4dae290432ab709f50b3878cec0638e698abfa5ae276cb85cd1`. [Source index](../../benchmarks/010-blocked-promotions/data/sources.json) |
| Rust and optimizer | Rust 1.85.0, locked release `fedot_pilot`, `distinct-v1`, population six and six ordered starters. Record binary, harness and `Cargo.lock` fingerprints before measurement. |
| Evaluator | Python 3.10.18, NumPy 1.26.4, scikit-learn 1.6.1 and FEDOT `d1875e7a1ba49c94d13c51d97ec78829bf459ca8`. Reuse the fitting seed 42. GOLEM `2ee6d82b9e4846598020e39d5f052bef2669a7e7` supplies the pinned dependency and parity reference. |
| Catalogue | Reuse the 009 catalogue with SHA-256 `bd0afb95942f9339d20b9603f7fb3e3520710ae6890ffc6b602f54f15baf5092`. |
| Host | Same Apple M3 Pro workload as 009 with one CPU evaluator worker and one model thread. Pin actual host, OS and runtime before measured work. |
| Evidence | Suite at `benchmarks/results/fedot-blocked-promotions/`. Sources, reserve and holdout use separate external roots. |

## Constitution check

| Principle | Design and acceptance |
| --- | --- |
| Behavior has a source | Reuse the 009 catalogue, objective, rank order, cutoff and reserve replay. Spec 010 governs the one-slot substitution and sealed stop. |
| Rust owns graph search | Rust drives every timed search. FEDOT fits and scores domain graphs. Shortlist and decision replay stay in the benchmark harness. |
| Verify normal entry points | Use live cutoff and fold parity, first-trial audits, exact-boundary fixtures and ordinary benchmark commands. |
| Match resources and work | Each pair has a single physical 330-second allowance, with the same four or fewer finalist fit attempts attributed to each selector. |
| Record evidence | Pin archive bytes and inspected groups, then bind each search, shortlist, confirmation and frozen decision to shared provenance. |
| Use the glossary | Use graph, objective, fitness, individual and evaluation in their existing senses. [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md) |

## Phase 0. Replay the pinned datasets

| Dataset | Predictors | Classes | Search rows / groups | Reserve rows / groups | Sealed holdout rows / groups | Validation fold rows |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| MovementAAL | 8 | 2 | 680 / 170 trajectories | 160 / 40 trajectories | 416 / 104 trajectories | 144, 144, 132, 132, 128 |
| UJI Pen Characters v2 digits | 10 | 10 | 600 / 30 writers | 200 / 10 writers | 400 / 20 writers | 120, 120, 120, 120, 120 |

Implement the two source parsers in
`benchmarks/fedot_pilot/blocked_promotions_data.py`. Use the source pin
definitions for exact arithmetic, row order and fixed group allocation.
Reuse `effective_groups` in `diversity_data.py`, `validate_assignment`
in `finalist_data.py` and `write_sealed_split` in `frozen_data.py`.
Check every archive, selected members, lineage and encoded row hashes
before staging. Reproduce the split files byte for byte. Preparation
records partition fingerprints, the normalized reserve root and the
separate seal. Only preparation is passed the primary source paths and
holdout root. [Independent archive replay](research.md#reproduce-the-pins)

## Phase 1. Run the shared search and build the shortlist

Register the `blocked_promotions` profile in `cv_data.py` with the
exact string margin `"0.010"` and the new source index. Reuse 009's
shared-only schedule in `timed.py`, `timed.rs` and
`finalist_benchmark.py`. Follow the existing worker entry points in
`main.rs` and `worker.py`. Accept the new profile's matching Rust
driver, split, dataset, seed, trial, restart and clock grant. Keep 004–009
dispatch and schedules compatible.

First choose the best live starter from the six verified receipts for
each dataset. For restart `r` use seed `5 × (trial − 1) + r`. Process
trials in ascending order, with the pinned dataset order inside each
trial. Use the existing supervisor, suite lock and journal replay to
prevent overlapping windows and duplicate launches.

In `finalist_confirmation.py`, reuse the original ordered pool of
distinct prediction vectors and the 009 shortlist calculation. Derive
the final shortlist from the same pool, comparing unrounded stored
scores to the same exact decimal threshold as the gate. Capture and
audit both orders and the replacement decision. The starter and
retained challengers keep their fit order. Charge this replayable
substitution to the same shortlist clock. If construction ends without
a complete on-time shortlist record, emit a terminal outcome with zero
reserve fit attempts. Audit diagnostics can count available candidates
from the saved search block without altering the terminal outcome.

## Phase 2. Confirm once and freeze both rules

In `finalist_benchmark.py`, reuse the suite-wide shortlist receipt and
one confirmation key per dataset and trial. Verify both cohorts'
shortlists and the prepared reserve root before any reserve read.
Deduct charged shortlist time from the 30-second confirmation grant.
The worker checks the profile, trial identity and frozen final order
before opening the expected reserve bundle. Independent replay checks
the score rows, cutoff, cleanup and at most one fit attempt per finalist.

Reuse `confirmation_record` and `quality_gate_decisions` from
`finalist_confirmation.py` for fallback, ties and both decisions.
Require matching shortlist and confirmation digests between the two
rules. The `freeze` command binds all 40 decisions, both starters and
the common search and reserve evidence. Reject `score` for this
profile before accessing scoring inputs, including with a valid-looking
freeze or planted scoring records.

## Phase 3. Report and verify from development evidence

Extend `finalist_score.py` with a development report for
`blocked_promotions`. The `compare` command independently reconstructs
both frozen decisions from the ledgers before reporting. Include
per-trial ranks and graph IDs, substitutions, strictly better reserve
scores, blocked reserve winners and their replacements. Summarize
primary counts across all scheduled trials, conditional denominators
and paired reserve weighted F1 on scored pairs. Use the same archive
to reconcile evaluation, fit and timing counts in the per-policy and
physical totals. Both commands finish with both holdouts sealed.

Pass cutoff and live fold parity before the first timed trial. Audit
both first search blocks before the remaining 90 windows, and both
first confirmations before the remaining 18. Verify both access
barriers using synthetic denied-open fixtures and the full suite's
phase receipts. A valid run with zero blocked promotions completes
the protocol. The 20 pairs allocate 6,600 seconds of physical timed
work and 13,200 seconds attributed across the two selectors.

## Design artifacts

- [Research and reproducible pins](research.md)
- [Benchmark records](data-model.md)
- [CLI and acceptance contract](contracts/benchmark.md)
- [Acceptance commands](quickstart.md)
- [Implementation tasks](tasks.md)
