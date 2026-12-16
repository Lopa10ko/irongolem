# Structural mutation and crossover

- [Mutation](../../crates/irongolem/src/golem/optimisers/genetic/operators/mutation.rs)
  reuses the per-population buffers to copy closed DAGs for insertion,
  deletion and edge addition. A private, named DAG can try insertions on
  one copy. An unsuccessful insertion leaves it untouched. A successful
  insertion adds a reachable node. The public insertion function and
  fallback retain their original comparison for other inputs. Structural
  edits still go through the verifier, even when the topology was valid
  before the edit.
- [Edge addition](../../crates/irongolem/src/golem/optimisers/genetic/operators/base_mutations.rs)
  reuses the node list and cycle result during failed attempts. It visits
  shared ancestors once per reachability check. Layer sampling still
  preserves path multiplicity.
- [Subtree exchange](../../crates/irongolem/src/golem/optimisers/genetic/gp_operators.rs)
  moves the private copy of the first donor into the second graph.
  [Replacement](../../crates/irongolem/src/golem/dag/linked_graph.rs)
  registers the copied subtree in preorder. Only its root can already
  have children in the recipient. Pruning removes links to and from
  deleted nodes in one pass, including the previous rule for shared
  ancestors. Sorting reuses the root lookup. Traversal keeps a single
  ordered result and cycle detection keeps one state per UID.
- [Child lookup](../../crates/irongolem/src/golem/dag/linked_graph/children.rs)
  keeps small edits in the packed list. Inserting past 64 links promotes
  the list to a map to bound the number of entries moved per edit. This
  is an engineering limit. It has not been tuned.

[Structural variation tests](../../irongolem-tests/tests/unit/optimizers/gp_operators/structural_variation.rs) cover the behavior described in the [specification](spec.md).
See the [verification commands](quickstart.md).
