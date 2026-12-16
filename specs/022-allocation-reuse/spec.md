# Spec 022 · Mutation buffers and retained memory

## Goal

Reduce peak resident memory during large, deep searches while preserving
[021](../021-indexed-mutation/progress.md) speed and exact search behavior.
The maintainer chose allocation profiling, scratch reuse and targeted
changes to retained graph storage. Keep the public graph API, full history,
CPU default, evaluation policy, device budget and [glossary](../../docs/GOLEM-GLOSSARY.md).
No new search policy, training runs, storage migration or holdout access.

GOLEM 0.5.0 at `2ee6d82b9e4846598020e39d5f052bef2669a7e7` establishes
the mutation and link operations in `golem/core/optimisers/genetic/operators/mutation.py`,
`base_mutations.py` and `golem/core/dag/linked_graph.py`. Preserve the 021
Rust rules including the order of child lookups and displaced nodes.

## Acceptance

| ID | Observable requirement |
| --- | --- |
| FR1 | Before optimization identify allocation counts, requested bytes, sizes and lifetimes for mutation, graph construction and history. Repeat after optimization. Verify matching trajectories. Keep diagnostics outside timed measurements. |
| FR2 | Reuse private mutation buffers across individuals and retries, without retaining parent graphs or leaking state across calls, sizes, fallbacks or callbacks. Keep independent fresh nodes, factory and RNG order, verifier edits and fitness semantics. |
| FR3 | Reduce retained allocations where measured. Preserve parent order, multiple references, node and child identity, links edited directly or through the graph API, equality, roots, full history, lineage and archives. |
| FR4 | Verify unit and regression checks, CPU replays and 24 live preflight searches before the matrix. Match the 021 ordered scores, graph and history digests, winners, requests, cache work, dispatches and memory limits. Abort on mismatch. |
| FR5 | Rerun 864 searches against a fresh 021 control, including 144 warm-ups. Publish mean and median elapsed time and memory, paired deltas, all raw observations, provenance and limitations. |

## Fixed decision rules

Follow the [021 matrix](../021-indexed-mutation/spec.md) with one fresh
process per observation, two alternating releases, one warm-up and five
paired seeds for each of 18 settings and four backends. Preserve the 019
timer and memory boundaries. No exclusions beyond preflight and warm-ups.
Use 021 from this run as the sole timing and memory control.

The target is 512 individuals with 16–18 nodes, three cache states, four
backends and five seeds (60 pairs). Require a positive median paired
reduction in peak RSS through search completion on this target. Report
live heap and per-setting results separately. Check speed retention by a
median paired elapsed ratio (021 / 022) of at least one on the target
and on all 360 measured pairs. Keep the 021 four-of-five criterion for
consistent wins per setting and the 019 CPU versus GPU criterion.
Report mixed results and any regressions. These are local observations
on arithmetic graphs and do not establish training performance.
