# Plan · 023

1. Check the pinned GOLEM 0.5.0 DAG and operator tests and current Rust behavior.
2. Before changing the operators, capture deterministic mutation and
   crossover outcomes on shared DAGs. Check child lookups and ordered
   graphs, rejected attempts, callbacks, odd tails, depth limits and
   independent ownership, including every node in both offspring.
3. Reduce repeated copies for insertion and subtree exchange. Avoid
   unnecessary construction of reverse edge maps for small edits. Keep
   the existing behavior for external links, cycles, direct edits and
   identifiers used in descriptions. Check the differential tests after
   each change. Keep scratch local and user callbacks outside locks.
