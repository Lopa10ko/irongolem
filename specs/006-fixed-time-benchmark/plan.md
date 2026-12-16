# Implementation plan for the fixed-time Rust and GOLEM benchmark

**Branch** `feat/port-golem-optimiser` · **Date** 2026-12-08 · [Specification](spec.md)

## Summary

Run the two existing search policies with 60 seconds each from driver
launch. Record valid completed evaluations as search proceeds so stopping
a blocked evaluator cannot discard the earlier results. Select winners
by development F1 from the on-time record. Freeze the entire suite before
refitting and scoring either holdout.

## Technical context

| Item | Pin or constraint |
| --- | --- |
| Host | Apple M3 Pro, 12 CPU cores, 18 GB RAM, arm64 macOS 26.6.2. Use one host, one CPU evaluator worker and one model thread. Capture actual hardware and OS in the suite manifest. |
| Rust | Rust 1.85 and a release `fedot_pilot` build. Pin the executable, code revisions and lockfile before timed launches. |
| FEDOT | Python 3.10.18, scikit-learn 1.6.1, NumPy 1.26.4, FEDOT `d1875e7a1ba49c94d13c51d97ec78829bf459ca8`, fit seed 42. |
| GOLEM | Native GOLEM 0.5.0 at `2ee6d82b9e4846598020e39d5f052bef2669a7e7`. Use the prior benchmark mutation, selection and inheritance settings. |
| Search | Rust `distinct-v1`, catalogue SHA-256 `bd0afb95942f9339d20b9603f7fb3e3520710ae6890ffc6b602f54f15baf5092`, six ordered starters and population six, with five folds per completed evaluation. |
| Time | 60.000 s from launch, 250 ms between group termination signals, 2.000 s maximum shutdown latency. Sample progress at 15, 30, 45 and 60 s. |
| Schedule | Seeds 1–10 on two datasets. Rust starts odd-seed pairs. GOLEM starts even-seed pairs. Run one driver at a time. Use a fresh evaluator and cache for every launch. |
| Storage | Index-only [data pins](../../benchmarks/006-fixed-time-benchmark/data/). Artifacts under `benchmarks/results/fedot-fixed-time-benchmark/`. Test data is staged outside the benchmark directory. |

## Constitution check

| Principle | Plan and verification |
| --- | --- |
| I. Behavior has a source | Pin native GOLEM and FEDOT with the existing [catalogue and evaluators](../005-rust-search-policy/plan.md). Document time control as a benchmark driver change and run the old fixed-fit fixtures. |
| II. Rust owns graph search | Rust retains selection, mutation, inheritance and lineage. The supervisor observes the run and enforces its deadline. FEDOT owns pipeline fitting and scoring. |
| III. Verify normal entry points | Use deterministic cutoff fixtures, real process fixtures, live FEDOT fold parity and both seed 1 pairs before the measured schedule expands. |
| IV. Match budget and resources | Both drivers get the same launch-to-cutoff time, host, worker and thread limits. Report startup, evolution, exchange and FEDOT work alongside coverage and quality. |
| V. Keep recoverable decisions | [Tasks](tasks.md) name dependencies, paths and evidence. The receipt pins all terminal records and accompanies the comparison. |
| VI. Use the glossary | Use graph, individual, fitness, evaluation, selection and inheritance consistently. [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md) |

## Phase 0. Verified dataset pins

| Dataset | Predictors | Classes | Development rows | Test rows | Validation fold sizes |
| --- | ---: | ---: | ---: | ---: | --- |
| ANN Thyroid | 6 | 3 | 3,656 | 3,406 | 731, 732, 732, 731, 730 |
| White Vinho Verde Wine Quality | 11 | 3 | 3,168 | 793 | 634, 634, 634, 633, 633 |

Pin the two [source archives](../../benchmarks/006-fixed-time-benchmark/data/sources.json) and their exact retained
source rows and split assignments. Use the official ANN Thyroid boundary
and a fixed stratified holdout for Wine Quality. The wine task predicts
three published-rating bands. Remove exact predictor duplicates when
their original labels agree. Check the source boundary and class support
before regenerating the five development folds. Both archive and fold
pins reproduced in a separate model-free check.
[Data provenance and partition recipe](research.md#data-and-partitions)

Extend `cv_data.py` to recognize the timed manifest and verify the archive
and assignments byte for byte. Bind the retained row map and split to
the manifest, then use `write_sealed_split` for the development matrix,
test features and test labels. The preparation process holds the archives.
Move both sealed partitions out of the suite before parity or search.
Timed drivers receive the development manifest, folds and catalogue.

## Phase 1. Deadline, event recording and replay

### Deadline and shutdown

Add a benchmark-only Python supervisor in `benchmarks/fedot_pilot/timed.py`.
Prepare its command, log paths and cache path before the clock starts.
Read `CLOCK_MONOTONIC` immediately before launching the full driver
command into a new process session. Pass the origin and absolute
60-second deadline to the driver and its descendants. Use Python's
`time.clock_gettime_ns(time.CLOCK_MONOTONIC)` and the existing locked
`libc` version in the Rust example for the same host clock. Record the
actual launch and stop events in nanoseconds.

Use one controller for each timed run. Acquire an exclusive suite
lock and require a fresh run path. Admit evaluation or fold work
only while the clock is strictly before the deadline. Count a validated
result whose completion timestamp is at or before it. Apply the
remaining time to both Rust worker startup and request waits. Recheck
the clock before each fold and root fit in the shared evaluator. Enforce
the absolute limit outside the driver so a blocking native fit, read,
write or startup can be stopped.

At cutoff, send SIGTERM to the process group. Escalate surviving
processes with SIGKILL after 250 ms. Reap the leader and verify that
the group is gone within 2.000 s of the shutdown trigger. Use the same
cleanup path for an early failure with descendants. Persist signal and
reap times. A driver that stops early with valid evidence remains a
terminal run. A late admission, late selection or timeout beyond the
shutdown tolerance invalidates the timed record. Launch the next
driver only after resource release is verified.

### Equal evaluation boundaries

Use the same point for both drivers to publish an evaluation. The
driver must have validated a complete five-fold result before
publishing its fitness to the optimizer. A validated completion event
is the evidence eligible for the winner and cutoff counts.

- **Rust** adds one-individual worker exchanges inside each existing
  population batch in timed mode. This makes early completions
  available even if a later individual in the batch is interrupted.
  Keep selection, inheritance and the six-individual population
  boundary in `bounded.rs`. Write completion events inside
  `Exchanges::evaluate` after reply validation, and record reuse
  when inheritance finalizes. The timed result can keep completed
  individuals from a partial final generation.
- **GOLEM** uses its existing native sequential dispatcher and the
  in-process FEDOT evaluator. Check the timer at dispatcher entry and
  before each individual. Record validated results in the objective
  callback before passing fitness back. Gate dispatcher calls even
  when GOLEM handles exceptions from an objective internally.
- **Both** use the same graph membership, fold and metric checks.
  Timed mode disables the 300-fit and nine-step limits. Turn off
  GOLEM's internal generation, stagnation and timer limits in the
  timed profile. Rust may stop when its legal edits are exhausted.
  Exercise version 005's fixed-fit command path in regression checks.

### Preserve results before stopping

Use an append-only event file for each writer, with run identity,
sequence, source and monotonic timestamp. Stage a complete evaluation
payload before appending its compact completion record. Publish the
fitness after the record is written. Record admissions and confirmed
fold work incrementally. A pending reservation without an admitted
evaluation contributes no evaluation count. An interrupted call with
ambiguous root work remains unknown. Separate this from any
confirmed root calls or evaluation errors.

Keep one writer per event file. Validate references and ignore only
an incomplete final record as explicitly unknown. Fail replay on
corrupt interior records or inconsistent timestamps. Finalize the
event evidence after the group is gone. The supervisor saves the
terminal run record from the journal prefix even if the driver never
writes its final report. Preserve any observed late event for diagnosis.
Compute the winner only from on-time validated completions. See the
[record contract](contracts/timed-benchmark.md).

## Phase order and evidence

1. Run controlled clock fixtures and real process fixtures with no
   models. Cover delayed startup, before/at/after cutoff, a late higher
   score, half a result, blocked I/O, inherited descendants and
   forced termination. Run a 60-second process fixture for each
   entry point on the pinned host. Verify continuation past 60
   evaluations and nine generations in a time-controlled fixture.
2. Verify the new input pins and both **live FEDOT fold parity**
   checks. Recompute aligned development predictions, root matrix
   digests and pooled F1. Record the common best starter for each
   dataset from the development parity evaluations.
3. Run **seed 1 on both datasets**, one pair each. Verify that the
   60-second clock includes startup, complete and distinct counts
   replay, late work is excluded, and every process exits.
   Preserve any valid terminal zero or partial result. Both pairs
   must pass timing and accounting before seeds 2–10 can run.
4. Run the remaining 36 searches serially. The seed 1 pairs become
   part of the 40-run receipt. Freeze both starters and all run
   outcomes, then reuse the cross-dataset refit and test-access gates.
5. Report throughput curves, prediction coverage, the three test F1
   contrasts per dataset and the adjusted intervals. Independently
   recompute totals, all available held-out F1 and the conclusion.

## Source paths and ownership

| Slice | Paths | Acceptance |
| --- | --- | --- |
| Inputs | `benchmarks/fedot_pilot/{cv_data.py,frozen_data.py,test_cv_data.py}` | Archive, retained row map, source boundary, class coverage and folds verified. |
| Supervisor and event replay | `benchmarks/fedot_pilot/{timed.py,test_timed.py}` | Valid on-time record survives driver interruption, and measured cleanup meets the bound. |
| Rust timed path | `benchmarks/fedot_pilot/{main.rs,timed.rs,worker.rs,cv.rs}`, `crates/irongolem/src/golem/optimisers/genetic/bounded.rs` | Driver-approved events survive interrupted singleton exchanges and preserve existing search behavior. |
| GOLEM and FEDOT | `benchmarks/fedot_pilot/{baseline.py,worker.py,evaluator.py,dag_evaluator.py,test_cv_evaluator.py}` | Same admission and completion accounting across the native objective and Rust worker. |
| Selection, scoring and report | `benchmarks/fedot_pilot/{cv_benchmark.py,test_cv_benchmark.py}` | Independent replay, seal validation, phase barriers and reproducible statistics. |

The benchmark supervisor and driver adapters own time enforcement.
The existing Rust search loop owns generation observations. Use the
[quickstart](quickstart.md) and [tasks](tasks.md) as the executable handoff.
