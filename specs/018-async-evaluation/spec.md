# Spec 018 · Asynchronous evaluation in Rust

An evaluator can prepare the next batch while Metal evaluates the previous one.
Keep the [glossary](../../docs/GOLEM-GLOSSARY.md), [015 evaluation contract](../015-batched-multi-objective/spec.md)
and [017 arithmetic workload](../017-metal-kernel-optimization/spec.md).
The [014 GOLEM 0.5.0 reference](../014-native-multi-objective/spec.md) at
`2ee6d82b9e4846598020e39d5f052bef2669a7e7` determines search behavior.
Asynchronous scheduling is a Rust extension. CPU evaluation remains the default.

## User scenarios and acceptance

1. **US1 · Evolve a population with an asynchronous backend.** The optimizer
   prepares and submits a second batch before collecting the first. Selection
   waits for all required results. Changing scheduling preserves the ordered
   archive, survivors, lineage and cache provenance under a fixed search seed.
2. **US2 · Overlap work under one memory limit.** A caller can submit a batch
   without waiting for GPU completion and later retrieve its scores. Device
   selection is explicit. Two outstanding submissions share one byte limit.
3. **US3 · Decide whether the overlap helps.** Rerun synchronous controls
   alongside asynchronous variants. Include the first preparation and final
   readback. Show measured overlap separately from observed throughput.

| ID | Required behavior |
| --- | --- |
| FR1 | Offer an opt-in asynchronous interface for external batch evaluators, including Metal. Support two submissions in flight. Reject overfill and collection on an empty queue. Consume submissions in order and reconcile rows by request ID. |
| FR2 | Use the normal evolutionary optimizer for initial evaluation, extension and offspring. Honor batch and time limits. Drain submissions before selection, history or cache publication. On error release outstanding work and publish no partial population or cache entries. Keep row failures isolated, inherited fitness intact and bounded cache admission deterministic. |
| FR3 | Preserve the 017 synchronous and streaming APIs. Use one aggregate 1 MiB Metal data buffer budget per active evaluator, including retained buffers and scratch. Reject unsupported group counts and insufficient space before submission. Never reuse live data or fall back silently. |
| FR4 | Verify all four GPU variants on hardware before timing. Require exact IDs and node counts and absolute loss error at most `1e-5 + 1e-5 × abs(cpu_loss)`. Check changing inputs, odd tails, overflow isolation, queue failures, reuse, a six-generation search and a warm restart. |
| FR5 | Use the paired comparison below. Independently audit observations and report evidence of temporal overlap, transfers, allocation and errors. A queued command alone is insufficient evidence of simultaneous work. |
| FR6 | Preserve earlier regressions including GOLEM and FEDOT checks, without unsealing holdouts. Check formatting, strict Clippy and Rustdoc. |

## Fixed comparison

Use eight consecutive batches per arm per round. Each batch contains the
same 256 indexed arithmetic DAGs and 16,384 f32 input and target pairs as
017. Assign separate request IDs across batches. Compare Rust CPU with
two and eight workers and synchronous 017 and asynchronous 018 Metal with
1, 4, 16 and 64 groups per graph. Reuse pools and pipelines. Disable score
caching. Use two warm-ups and ten measured rounds with rotating order.
Time packing through all host-visible results including transfers and
queue drain. Exclude fixture creation, compilation and parity checks.
Retain all observations and abort on invalid work.

Report mean and median of `2048 / elapsed_seconds`, paired wins and per-arm
successes. Compare each group count with its synchronous counterpart. The
primary comparison is 64 groups, the previous best median. Higher median
throughput with equal valid scores supports a local benefit. A GPU advantage over CPU
requires the same comparison against the faster CPU pool. No automatic
backend selection or cross-generation speculation is in scope.
