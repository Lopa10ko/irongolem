# Spec 016 · Hardware evaluation of arithmetic graphs

A Rust caller can select an Apple GPU, bound the memory used for graph
evaluation and obtain the same choices as the CPU for a supported
multi-objective search. Keep the [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md)
and [015 batch contract](../015-batched-multi-objective/spec.md).
[GOLEM 0.5.0](https://github.com/aimclub/GOLEM/tree/2ee6d82b9e4846598020e39d5f052bef2669a7e7/golem/core/optimisers)
remains the search reference. Device execution is a Rust extension.

## User scenarios

1. **US1 · Select a GPU.** List available devices with their numeric
   registry IDs and limits. Choose one by ID and set a byte ceiling.
   Reject an unavailable device, unsupported graph or oversized batch
   with a clear error. Never switch to CPU implicitly.
2. **US2 · Optimize on the GPU.** Evaluate arithmetic DAGs against
   caller-supplied input and target pairs. Minimize mean squared error
   and node count through the 015 entry point. Compare with the native
   Rust objective and inspect the resulting population and Pareto archive.
3. **US3 · Measure throughput.** For the same fixed graphs and samples
   report end-to-end graphs per second on Metal and on Rust with two
   and eight CPU workers. Include the cost of crossing the device boundary.

## Requirements

| ID | Observable requirement |
| --- | --- |
| FR1 | Enable Metal explicitly on macOS. Report registry ID, name, unified-memory status and maximum buffer size. Keep the default CPU build portable. Fail on missing devices or failed command completion. |
| FR2 | Check sizes with overflow protection before allocation. Round the usable ceiling down to whole host pages to allow for buffer padding. Bound all backend-owned GPU data buffers including sample, graph and output bytes. Check the actual allocation against the cap. Exclude host containers, compiled pipelines and driver internals from the stated budget. Reject an oversized dispatch before submission. |
| FR3 | Accept finite nonempty f32 pairs and one-output arithmetic graphs of 1–32 nodes. Respect topology, shared parents and operand order. Reject unknown operations, unsupported parameters and incorrect arity. Require quality `loss` then complexity `complexity`. Return one row per request ID. Non-finite scores fail that individual. |
| FR4 | Perform prediction, squared-error reduction and node counting on the selected GPU. Check results only after synchronization. Preserve the 015 failure, cache and history rules, including no fallback and no publication after a failed batch. |
| FR5 | Before timing, verify a real completed Metal dispatch, an explicit device rejection and a memory rejection. Compare every score and ID, then compare survivors and archive order with the 014 six-generation arithmetic example. Require exact complexity and loss error at most `1e-5 + 1e-5 * abs(cpu_loss)`. |
| FR6 | Run the agreed paired comparison below. Save raw measurements, hardware identity, build, limits, work counts and validation outcomes. Include packing, upload, synchronization and readback. |
| FR7 | Keep earlier active tests passing, preserve the CPU-only path and avoid access to sealed holdouts. |

## Fixed throughput check

Use one observation per completed 256-graph batch on 16,384 samples.
Run two warm-ups and ten measured rounds per backend, alternating the
starting backend. Disable the cache. Use the same graph order, input
pairs, metric layout and f32 arithmetic on all three paths. Start at the
indexed graphs and stop at host-visible score rows. Exclude fixture
construction, pool setup and shader compilation. Check every round and
abort on parity loss. Report the mean and median of per-round graphs/s.
A local throughput improvement requires a higher median than the faster
CPU control with the same successful work. Report a loss as measured.

This milestone covers a real evaluator for a specified graph domain.
Arbitrary Rust closures, FEDOT model fitting, GPU graph mutation and
non-Metal GPU runtimes remain outside the scope.
