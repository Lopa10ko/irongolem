# Spec 023 · Structural mutation and subtree crossover

## Goal

Reduce repeated copying when editing private offspring. Cover insertion,
deletion, edge addition and subtree exchange.

Keep the [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md), public graph API,
CPU default, evaluation semantics, history, survivor selection and archive.
Use GOLEM 0.5.0 at `2ee6d82b9e4846598020e39d5f052bef2669a7e7` as the
behavioral reference and [022](../022-allocation-reuse/spec.md) as the exact
Rust control. No training, holdout access or change to the search policy.

## Acceptance

| ID | Observable requirement |
| --- | --- |
| FR1 | Compare three workloads separately. Exercise insertion, deletion and edge addition without crossover, subtree crossover without mutation, and crossover followed by mutation. Count actual changes and distinguish rejected attempts and skipped pairs. |
| FR2 | Preserve RNG and factory call order, probability boundaries, retries, unchanged candidates, verifier calls and the two independent depth checks. Preserve the existing treatment of ancestors shared across branches. |
| FR3 | Preserve node order, ordered incoming links, child lookup order, root selection, node content, repeated links and equality. Neither successful edits nor failed attempts may change the parent or leak mutable nodes between offspring or retries. Preserve fitness and parent operators. |
| FR4 | Test both operators against 022 and the relevant GOLEM tests. Require matching ordered graphs, scores, evaluation work, history, lineage and archives across seeded regression cases. |
