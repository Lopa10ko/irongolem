# Mutation buffers and child lookup

1. [Mutation](../../crates/irongolem/src/golem/optimisers/genetic/operators/mutation.rs)
   reuses the [index buffers](../../crates/irongolem/src/golem/dag/linked_graph/indexed.rs)
   for each population call and retries. They hold integer indices and
   traversal state. Every attempt rebuilds the mapping from live links.
   The buffer that marks children becomes the shuffled candidate list
   after finding the root. Mutable nodes remain private to each candidate.
2. [Linked graphs](../../crates/irongolem/src/golem/dag/linked_graph.rs)
   can now build their [child lookup](../../crates/irongolem/src/golem/dag/linked_graph/children.rs)
   as one contiguous list of reverse edges. Stable grouping preserves
   registration order, including displaced children. Construction walks
   roots iteratively in the existing order. A structural edit converts
   the packed list to an editable map on demand. Direct link edits still
   participate in child and root lookups.

[Child lookup tests](../../irongolem-tests/tests/unit/dag/graph_comparison.rs) and [mutation tests](../../irongolem-tests/tests/unit/optimizers/gp_operators/mutation/indexed.rs) cover the behavior described in the [specification](spec.md).
See the [verification commands](quickstart.md).
