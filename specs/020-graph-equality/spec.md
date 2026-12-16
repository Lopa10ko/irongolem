# Spec 020 · Native graph equality

## User scenarios

1. A graph caller gets the same equality decision after building, cloning
   or editing a graph. Comparisons of ordinary DAGs avoid constructing
   recursive descriptions and repeated expansion of shared ancestors.
2. Evolution spends less time comparing a mutated graph with its parent
   and deciding whether to cross two parents. Random draws, retries,
   verification, fitness reuse and history retain their existing meaning.
3. A maintainer can attribute cost changes to equality, mutation and
   crossover separately in complete [019 searches](../019-search-profile/spec.md).

## Contract and reference

Use the [glossary](../../docs/GOLEM-GLOSSARY.md) and GOLEM 0.5.0 at
`2ee6d82b9e4846598020e39d5f052bef2669a7e7`. The reference for the root
set is `golem/core/dag/linked_graph.py` and the recursive parent rule
comes from `graph_node.py`. Preserve the 019 Rust semantics where they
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
| FR4 | Reproduce all 019 trajectories, ordered score digests, cache work, population and archive histories and byte limits, including live Metal preflight. Compare four release builds in the same session, interleaving their order for each workload. Abort on mismatched work or search behavior. |
| FR5 | Keep every observation. Report mean and median search time, paired effects at each step, stage times, peak memory and limitations. Check earlier specs and keep holdouts sealed. |

## Fixed comparison

Use the original 019 runner workload, 18 settings, four CPU and Metal
backends, fresh processes, one warm-up and five paired measured seeds.
The 1,728 searches include 288 warm-ups. Rerun the unmodified baseline,
then compare cumulative builds with structural equality, with the mutation
change, and finally with crossover. Use the same binary for each build's
preflight and measured runs. No new tuning or changes to the cache,
objective, evaluation backend, glossary or CPU default.

Report each adjacent comparison and the final build against the fresh
baseline. Within each of the 72 setting and backend combinations, count a
consistent speedup only with a lower median and at least four paired wins
in five. Summarize the 360 paired elapsed-time ratios using their median,
alongside totals and per-setting results. The 019 CPU versus GPU criterion
still applies. These are local descriptive measurements.
