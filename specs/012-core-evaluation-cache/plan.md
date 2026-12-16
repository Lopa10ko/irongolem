# Implementation plan · Rust evaluation cache

Base `48c83b4` plus the local 007–011 work. Keep the existing public
optimizer callbacks. The orchestrator owns integration, acceptance and
documentation. The split assignment uses the existing 011 inputs.

## Library design

- Use structural equality and hashing on `ConvertedGraph` and
  `ConvertedNode`. Node and edge order, shared parents and operation
  arguments remain observable. Avoid JSON serialization on each lookup.
- Put a workload-scoped evaluation cache beside bounded search in
  `crates/irongolem/src/golem/optimisers/genetic`. One owner controls
  its lifetime. A result stores exact finite fitness, source ID, restart
  and an optional caller payload. Borrow the payload on reuse.
- For native objectives, give the evaluator only the missing requests.
  Reassemble replies by ID and validate the entire response before
  storing new entries. Keep a reusable, explicitly sized Rayon pool for
  CPU dispatch. The general evaluation dispatcher and bounded callers
  use the same pool implementation. No per-batch pool creation or global
  worker changes. Test thread identity across three populations.
- For the timed pilot, validate predecessor windows and manifests before
  importing fresh successes. Every hit still goes through admission,
  journal completion and cutoff. FEDOT fold predictions and physical
  counters stay in the adapter. Keep JSON only at the data boundary.

## Acceptance and controls

Use the [011 controls](../011-cross-restart-cache/plan.md) and
[012 assignments](../../benchmarks/012-core-evaluation-cache/data/sources.json). Parkinson and Anuran each have
one pair. Use the existing Rust policy with a cold evaluator for each
restart as control. Match arms on search seeds 1–5, catalogue, one
worker and one model thread, five separate 60-second grants and 30
seconds for reserve selection. No time transfers. Compare each winner
with the same best starter. Reserve F1 is weighted and higher is better.

Keep the original test membership, take the next reserve only from old
search groups, and reassign five folds across the remaining development
groups. The policy fingerprint chooses the assignment. Verify frozen
rows, exact duplicates, class support, and group separation. Never pass
test paths to workers. Run cutoff and parity before search. Require
search receipts before confirmation, then audit and freeze all decisions
before reporting. Keep raw logs under
`benchmarks/results/fedot-core-evaluation-cache/`. No Python GOLEM changes.

## Review

FR1–FR3 cover native behavior and FR4–FR5 cover the consumer.
The core accepts deterministic results only. The caller must describe
all objective inputs in the scope. The benchmark binds those inputs to
the validated manifest and confines the cache to one trial. Previous
specs remain separate, reproducible protocols. No glossary changes.
