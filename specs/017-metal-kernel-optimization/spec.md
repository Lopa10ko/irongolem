# Spec 017 · GPU kernel optimization and large workloads

Keep the [016 arithmetic problem](../016-metal-evaluation/spec.md),
[015 evaluation rules](../015-batched-multi-objective/spec.md) and
[GOLEM glossary](../../docs/GOLEM-GLOSSARY.md). Evolution stays in Rust.
The CPU remains the default. Metal is opt-in and device selection stays
explicit. The GPU implementation extends the Rust evaluator. The search
reference remains GOLEM 0.5.0 at `2ee6d82b9e4846598020e39d5f052bef2669a7e7`.

## User scenarios

1. **US1 · Evaluate the same graphs with less repeated work.** Run the
   original GPU path or split one graph's samples over multiple threadgroups.
   The caller sees the same IDs, metric order, failure isolation and
   evolutionary decisions on the reference search.
2. **US2 · Work within memory limits.** Feed data larger than the GPU
   allowance in pieces. Reuse scratch space across dispatches. Bound
   converted requests and optional cache storage. Keep saved history
   complete without extra whole-history copies.
3. **US3 · Decide where to evaluate.** Compare all requested variants
   against fresh CPU controls and the original GPU in the same rounds.

## Acceptance

| ID | Contract |
| --- | --- |
| FR1 | Keep the 016 constructor, shader, input graphs, f32 CPU controls and single-dispatch rejection behavior available. Explicitly select 1, 4, 16 or 64 groups per graph for the optimized kernel. Reject unsupported group counts. No implicit GPU selection or CPU fallback. |
| FR2 | Evaluate multiple samples per instruction. Merge partial results on the GPU. Cover shared parents, ordered binary operands, all supported graph lengths and uneven sample tails. Preserve exact IDs and node counts. Require absolute loss error at most `1e-5 + 1e-5 * abs(cpu_loss)`. Check actual GPU completion, the six-generation archive, survivor order and warm restart for every variant. |
| FR3 | Account for all Metal data, including partial sums, under the page-rounded ceiling. Release the old buffer before growth. Refill graph and sample inputs even when reusing the buffer. Test a rejected budget, repeated submissions, and a streamed workload larger than the cap with a short last piece. Never publish partial results on error. |
| FR4 | Replace per-batch copies of edges and identifiers in the optimized packer with instructions and offsets. Keep the 32-node limit and identical validation. Bound transient converted requests by the dispatch limit. Allow a caller to cap retained multi-objective cache entries. Preserve first-success provenance and atomic cache updates. Save full histories and lineage without cloning the history. |
| FR5 | Report every measured backend using the protocol below. Keep all measurements, verify each against CPU scores, and separate device command time from elapsed time. |
| FR6 | Run the default and Metal workspaces, public hardware replay, prior regression suites, formatting, Clippy and Rustdoc. Preserve the glossary, earlier benchmark protocols and sealed holdouts. |

## Fixed comparison

Use the 016 batch of 256 arithmetic DAGs and 16,384 samples. The seven
arms are the two- and eight-worker Rust CPU controls, the original
single-group Metal kernel and the four optimized variants. Rotate order.
Run two warm-ups and ten measured rounds per arm, without evaluation
caching. Use a 1 MiB Metal buffer ceiling per evaluator. Include packing,
uploads, both compute passes where needed, synchronization and readback
from indexed inputs to host score rows. Exclude fixture and pipeline
creation and validation. Compare mean and median graphs per second.

The 016 criterion for a local throughput advantage is higher median
throughput than the faster CPU control with equal successful work.
Also report paired wins. A fastest setting on one device and one
workload does not establish a general dispatch policy. Keep CPU as the
default throughout this milestone.
