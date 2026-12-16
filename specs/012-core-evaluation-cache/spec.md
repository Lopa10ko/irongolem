# Spec 012 · Reuse graph evaluations in the Rust optimizer

The [rewrite](../../docs/IRONGOLEM-SCOPE.md) needs the same evaluation
behavior for a native objective and a downstream model fitter. [Spec 011](../011-cross-restart-cache/spec.md)
demonstrated reuse in the FEDOT pilot. Make that behavior available to
[bounded search](../001-core-graph-search/spec.md) callers without starting Python.

## User scenarios and testing

1. **P1. A Rust caller repeats a deterministic search.** Five seeded restarts
   over a finite graph space must give exactly the same per-seed histories,
   failures, stop reasons and rankings as fresh evaluations. A backend
   receives only misses, in batches, with original request IDs. It may
   complete out of order. An all-hit batch performs no objective work.
2. **P1. A caller changes the workload.** The same graph with different
   parameters, edges, training rows, scoring settings or fit seed must
   require a fresh evaluation. Only completed successes from a strictly
   earlier restart qualify. A failure remains eligible for retry.
3. **P1. FEDOT consumes cached evaluations.** Repeat the two matched Spec 011
   trials on rotated development folds. Reproduce each hit from an earlier
   fresh evaluation. Freeze every shortlist before opening either reserve.
   The holdouts stay sealed throughout.

## Requirements

| ID | Observable requirement |
| --- | --- |
| FR1 | Opt in per deterministic workload. Preserve exact ordered graph identity including parameters and topology. Different individuals may request the same graph. |
| FR2 | Preserve the first finite success and optional evaluator data. Rebind the current result ID while retaining the source restart and ID. Never reuse failed, unfinished, same-restart or future evaluations. |
| FR3 | Batch misses must support local and external objectives. Reject ambiguous, missing or foreign replies before publishing any success from that batch. Keep existing APIs and inheritance counts intact. |
| FR4 | Preserve the Spec 011 cutoff, fold, provenance, resource, winner and reporting contracts. Count cache work inside the grant. Confirm finalists with fresh fits. |
| FR5 | Repin development groups only. Keep both sets of test rows and groups identical to 011. Refuse mixed pins and access to either test set for evaluation. |

## Success criteria

- The native fixture passes cold, mixed, warm and malformed batches, and
  matches fresh optimization across all five restarts. Demonstrate CPU
  batch dispatch with an explicit worker limit.
- Reproduce source assignments, six-starter fold parity, all 20 search
  windows and four confirmation decisions under the [011 criteria](../011-cross-restart-cache/spec.md#success-criteria).
  Report distinct graphs and prediction vectors, completions, hits, fits,
  and mean and median reserve F1 against current Rust and the best starter.
  Report any loss of coverage or quality.
- The two development assignments overlap across repetitions. They test
  sensitivity to group assignment. Neither supplies independent test evidence.

The [glossary](../../docs/GOLEM-GLOSSARY.md) is unchanged. The Python
[GOLEM 0.5.0 dispatcher](https://github.com/aimclub/GOLEM/blob/2ee6d82b9e4846598020e39d5f052bef2669a7e7/golem/core/optimisers/genetic/evaluation.py)
resets a remote graph cache for each population. Reusing deterministic
fitness across restarts is a Rust extension. GPU execution, new search
policies and changes to other specs' protocols are outside this slice.
