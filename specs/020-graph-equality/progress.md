# Graph equality

[Graph equality](../../crates/irongolem/src/golem/dag/equality.rs)
assigns a local ID to each distinct node label and sorted list of parent
IDs. It compares complete keys, visits each shared ancestor once per
graph and discards all IDs after the comparison. Repeated parents still
count. Duplicate outputs collapse into a set. The graph also
[finds roots](../../crates/irongolem/src/golem/dag/linked_graph.rs)
by scanning live links and checking remaining indexed children.

[Mutation](../../crates/irongolem/src/golem/optimisers/genetic/operators/mutation.rs)
checks the verified candidate and can stop at the first differing label
along a single-parent path. It avoids copying the parent individual and
comparing it with itself when every attempt fails.
[Crossover](../../crates/irongolem/src/golem/optimisers/genetic/operators/crossover.rs)
uses the same comparison and keeps skipped pairs in the input vector.

[Graph comparison tests](../../irongolem-tests/tests/unit/dag/graph_comparison.rs) cover the behavior described in the [specification](spec.md).
See the [verification commands](quickstart.md).
