# Indexed mutation

- [Indexed storage](../../crates/irongolem/src/golem/dag/linked_graph/indexed.rs)
  uses a flat array of parent indices, offsets and child counts for one
  attempt. A traversal detects cycles and checks full reachability from one
  root. It also prepares the root-first order used after replacement.
  The representation borrows the active node list and uses O(V + E)
  temporary space. It keeps no state between attempts.
- [Mutation](../../crates/irongolem/src/golem/optimisers/genetic/operators/mutation.rs)
  chooses an exchange with the [existing shuffle and node factory](../../crates/irongolem/src/golem/optimisers/genetic/operators/base_mutations.rs)
  before constructing the private result. The indexed path removes the
  intermediate recursive graph clone, rewiring and re-sort. The returned
  graph still needs independently mutable nodes and fresh UIDs. It skips
  copying a replaced primary's content. When a replaced node has parents,
  020 also exposes the displaced node through child lookup. The private
  copy retains this behavior and the original child order.
- The [built-in verifier](../../crates/irongolem/src/golem/optimisers/genetic/params.rs)
  has a shared stateless instance. Only that exact verifier can use the
  proof from the index. Acyclicity excludes self-loops and full reachability
  from one root guarantees connectivity, including the valid singleton.
  The replacement uses the same links. A custom verifier always runs
  on a private candidate, including when no exchange is available.
  Equality is checked after any callback edits.
- Multiple roots, cycles, empty graphs, duplicate parent edges or external
  parent references use the linked path before any exchange draws.
  Other mutation types retain their existing implementations. No public
  graph storage migration or glossary changes were made.

[Mutation tests](../../irongolem-tests/tests/unit/optimizers/gp_operators/mutation/indexed.rs) cover the behavior described in the [specification](spec.md).
See the [verification commands](quickstart.md).
