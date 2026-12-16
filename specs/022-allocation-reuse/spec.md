# Spec 022 · Mutation buffers and retained memory

## Goal

Reuse temporary storage for mutation and compact the reverse edges of
linked graphs. Preserve [indexed mutation](../021-indexed-mutation/spec.md),
the public graph API, full history and evaluation behavior.

GOLEM 0.5.0 at `2ee6d82b9e4846598020e39d5f052bef2669a7e7` establishes
the mutation and link operations in `golem/core/optimisers/genetic/operators/mutation.py`,
`base_mutations.py` and `golem/core/dag/linked_graph.py`. Preserve the 021
Rust rules including the order of child lookups and displaced nodes.

## Acceptance

| ID | Observable requirement |
| --- | --- |
| FR1 | Reset indices and traversal state before reading a new graph. Check repeated calls and retries with different graph sizes. |
| FR2 | Reuse private mutation buffers across individuals and retries, without retaining parent graphs or leaking state across calls, sizes, fallbacks or callbacks. Keep independent fresh nodes, factory and RNG order, verifier edits and fitness semantics. |
| FR3 | Compact child storage. Preserve parent order, multiple references, node and child identity, links edited directly or through the graph API, equality, roots, full history, lineage and archives. |
