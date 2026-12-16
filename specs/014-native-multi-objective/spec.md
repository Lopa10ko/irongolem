# Spec 014 · Native multi-objective graph optimization

A Rust caller can minimize validation loss and graph complexity together,
inspect the alternatives after evolution and recover the same choices from
history. The [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md) defines fitness,
dominance and inheritance. This extends [native evolution](../013-native-evolution/spec.md)
and preserves the single-objective and fixed-budget contracts.

## User scenarios and acceptance

**US1 · Define the objective.** A caller supplies named quality and
complexity metrics. Evaluation, history, archive ordering and improvement
tracking agree on vector positions. A failed component invalidates that
individual. A complete failure at initialization produces a clear error.

**US2 · Inspect the trade-offs.** For loss and complexity pairs (1, 4),
(2, 2), (3, 5) and (4, 1), keep the first, second and fourth.
An incoming (2, 1) removes (2, 2) and (4, 1). The caller can obtain the
scored individuals without re-evaluating the graphs. A graph-only call
returns the same ordered choices.

**US3 · Evolve and select survivors.** A seeded run creates new graphs
and records the selected population and archive after each generation.
With steady-state inheritance, parents and evaluated offspring compete
for the configured population size. An independent replay of their
fitness vectors must reproduce the selected UIDs. Single-objective
search keeps its existing behavior.

## Requirements

| ID | Contract |
| --- | --- |
| FR1 | Minimize quality metrics first, then complexity. Rust maps have no insertion order. Sort names within each group. Reject ambiguous names, missing scores, errors and non-finite components. Keep any valid individuals. |
| FR2 | Use strict Pareto dominance on every weighted component of equal-length finite vectors. Equal and incomparable vectors do not dominate each other. Do not truncate or pad malformed vectors to compare them. |
| FR3 | Maintain a lexicographically ordered archive over accepted populations. Remove dominated members. Keep equal scores on different graphs. A standalone front identifies repeats by UID. The optimizer uses GOLEM's fitness, graph and native-generation similarity. Exact score ties put the new individual first. Zero archive capacity means unbounded. The optimizer limit is five times keep_n_best. |
| FR4 | Select by SPEA2 by default for a multi-objective run, with explicit selector overrides honored. Deduplicate by UID in stable order. Prefer nondominated individuals, fill remaining slots by strength and density, and trim a crowded front by its sorted neighbor distances. Return no survivors for a zero target. Repeat a sole candidate to fill a positive target, as in GOLEM. Honor both 013 inheritance schemes. Disable single-objective elitism. |
| FR5 | Expose the scored final archive through the native optimizer and Golem facade, including when history is disabled. Preserve the graph-only APIs. Keep final choices, objective metadata, lineage and archive snapshots aligned. Reject mismatched metric names, groups or mode before starting. Prevent a second run from mixing results with a completed search. |
| FR6 | Run the Rust workspace and earlier regression checks. Verify the pinned Python source, replay deterministic cases in Rust, and record any differences. Leave the FEDOT protocols, glossary, Python reference and sealed holdouts unchanged. |

## Reference and deliberate differences

Use [GOLEM 0.5.0 at 2ee6d82](https://github.com/aimclub/GOLEM/tree/2ee6d82b9e4846598020e39d5f052bef2669a7e7/golem/core/optimisers).
The reference cases cover objective order, dominance, archive updates,
UIDs, selection and inheritance. Two small counterexamples in the
[fixture](../../benchmarks/014-native-multi-objective/data/reference.json) retain both observed and intended outcomes.

- At capacity, Python removes an incumbent before inserting a new
  nondominated point. Rust considers the newcomer when evicting the
  worst primary score. A worse newcomer cannot displace a better point.
- When filling a short front, Python leaves earlier neighbors at zero
  distance. Rust computes distances to every other candidate and uses
  the floor of the square root of the population size as a one-based
  neighbor rank. This removes the bias from missing distances.

Malformed inputs fail closed. Python's exception-to-invalid convention
maps to fallible Rust metrics. Programmer panics are outside this contract.
A fixed trace compares ordered graph identities. Each language keeps its own random number generator.
The scope excludes new FEDOT trials, GPU work and adaptive policies.
