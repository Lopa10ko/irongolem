# Spec 015 · Batched multi-objective evaluation

A Rust caller can evaluate a population on CPU workers or send the same
work to a device backend. Evaluation order, chunk size and cache hits must
preserve the choices made by [Spec 014](../014-native-multi-objective/spec.md).
Use the [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md) and the existing
[restart rules](../012-core-evaluation-cache/spec.md).

## User scenarios

1. **US1 · CPU evaluation.** Run the same objective with one or several
   workers. Score the starting population, any extension and offspring
   through the normal optimizer. Keep previously scored individuals,
   order, lineage, generation counts and the Pareto archive.
2. **US2 · Deterministic restarts.** Reuse complete scores on an exact
   graph match within one workload. Inspect how much work ran and which
   evaluation supplied each hit. Keep failures eligible for a later retry.
3. **US3 · Device evaluation.** A caller can pack a batch into numeric
   buffers, compute all metrics together and return rows in any order.
   A backend error reaches the caller, including during reproduction.

## Requirements

| ID | Observable contract |
| --- | --- |
| FR1 | Require a nonempty multi-objective layout with unique names in 014 order. Match names, metric groups and mode before work. Retain the existing optimizer and graph-only calls. |
| FR2 | Use positive batch and worker limits. Reuse a private CPU pool. Submit only individuals that need scores. Restore the domain graph before evaluation. Keep the 014 order of new successes followed by already valid individuals. |
| FR3 | Each request has a unique ID in the evaluator. Match each reply by ID. Reject a missing, repeated, foreign or wrong-width row, interruption or unavailable backend. Publish no new cache entries for that population on such errors. Propagate errors without a retry or silent CPU fallback. A per-row failure or non-finite score excludes that individual only. |
| FR4 | Cache only on explicit opt-in. Match workload, ordered metrics and exact ordered graph including operations, parameters and edges. Keep the first complete finite vector. Require a strictly earlier restart. Preserve the current UID and lineage, and expose the source restart and request ID on a hit. Never send an empty batch. |
| FR5 | Expose counts of requests, submitted graphs, batches, failed scores, cache hits and already valid individuals. On completion reconcile requests with submissions plus hits. A warm replay has zero physical submissions. |
| FR6 | Provide a device-independent batch interface, checked numeric graph buffers with graph boundaries and ordered edges, and row-major scores. The caller encodes each operation and its parameters. Device selection, allocation, precision conversion and synchronization belong to the backend. |
| FR7 | Verify the pinned 014 result, both inheritance schemes, saved history and operation without history. Run prior regressions. Keep the glossary, benchmark protocols, reference code and sealed holdouts unchanged. |

## Acceptance and limits

Use the [014 trace](../../benchmarks/014-native-multi-objective/data/reference.json) from
[GOLEM 0.5.0](https://github.com/aimclub/GOLEM/tree/2ee6d82b9e4846598020e39d5f052bef2669a7e7/golem/core/optimisers).
Compare labels, exact scores, parent links, ordered survivors and the
returned front across CPU, reordered external replies, cold, mixed and
warm restarts. Compare archive UIDs inside each history, since each run
creates its own UIDs. The cold run evaluates all 12 graphs exactly once.
A fresh failure cannot supply a hit. Test a malformed later chunk and a
failure after initialization. Keep a completed earlier population intact.

The caller supplies a stable workload identity covering data, folds, fit
seed, objective implementation and numerical settings. Callbacks must be
read-only and deterministic for caching. The optimizer checks its time
limit before admitting a population, including cache hits, and again
before each physical batch. A synchronous backend owns cancellation
of its in-flight work. Tests use a host implementation of the device
contract. GPU kernels, device scheduling and throughput claims need a
separate workload and hardware verification.
