# Spec 020 · Native graph equality

## User scenarios

1. A graph caller gets the same equality decision after building, cloning
   or editing a graph. Comparisons of ordinary DAGs avoid constructing
   recursive descriptions and repeated expansion of shared ancestors.
2. Evolution spends less time comparing a mutated graph with its parent
   and deciding whether to cross two parents. Random draws, retries,
   verification, fitness reuse and history retain their existing meaning.

## Contract and reference

Use the [glossary](../../docs/GOLEM-GLOSSARY.md) and GOLEM 0.5.0 at
`2ee6d82b9e4846598020e39d5f052bef2669a7e7`. The reference for the root
set is `golem/core/dag/linked_graph.py` and the recursive parent rule
comes from `graph_node.py`. Preserve the existing Rust semantics where they
differ. The Rust node label renders parameters with Rust debug formatting
and uses the UID for an empty name. Its cycle marker follows a path of
UIDs. Python crossover checks object identity. Rust already checks graph
equality before drawing a probability. Keep the Rust ordering so existing
seeded callers reproduce their results.

| ID | Acceptance |
| --- | --- |
| FR1 | Match the previous set of root descriptions, including empty and rootless graphs, multiple and duplicate outputs, repeated parents, shared and copied subgraphs, reordered parents, node parameters, ignored extra data, cycles, UID aliases and arbitrary label text. Keep public descriptive IDs and ordered evaluation keys unchanged. |
| FR2 | Use exact structural comparison on DAGs. A hash collision alone must never establish equality. Read live links on each comparison, with no persistent summaries on mutable nodes. Test deep and highly shared DAGs without expanding them into trees. |
| FR3 | Optimize mutation and crossover as separate changes. Preserve no-op detection, custom verifier effects, parent isolation, retries, successful offspring, odd populations, preexisting fitness, lineage and random draw order including at probability zero. |
