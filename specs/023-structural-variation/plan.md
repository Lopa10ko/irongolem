# Plan · 023

The main session owns [Spec 023](spec.md), the Rust implementation and
verification. Use the existing Spec Kit 1.4.0 setup. The checkout through
022 contains uncommitted changes over 48c83b4. Use the recorded hashes
from 019 through 022 to identify the control.

1. Check the original 022 executable and its 71 source hashes. Check the
   pinned GOLEM 0.5.0 DAG and operator tests and current Rust behavior.
2. Before changing the operators, capture deterministic mutation and
   crossover outcomes on shared DAGs. Check child lookups and ordered
   graphs, rejected attempts, callbacks, odd tails, depth limits and
   independent ownership, including every node in both offspring.
3. Reduce repeated copies for insertion and subtree exchange. Avoid
   unnecessary construction of reverse edge maps for small edits. Keep
   the existing behavior for external links, cycles, direct edits and
   identifiers used in descriptions. Check the differential tests after
   each change. Keep scratch local and user callbacks outside locks.
4. Give both releases the same profiling code. Record actual accepted
   edits independently of survivor counts. Check the ordered requests
   before scoring and follow intermediate crossover parents when checking
   lineage. Rebuild both binaries from a reversible delta in temporary
   source copies. Require preflight parity before the paired comparison.
5. Check every record and the coverage of the suite independently.
   Verify the earlier search fixture and repository checks. Archive the
   observations and build inputs in [benchmarks](../../benchmarks/023-structural-variation/).
   Record the commands and limitations in the [reproduction guide](quickstart.md).
