# Spec 021 · Indexed storage for mutation

## Scope

Build single-operation mutation candidates with less copying. Preserve the
public graph API, the [graph equality rules](../020-graph-equality/spec.md)
and the existing selection and evaluation policies.

Use GOLEM 0.5.0 at `2ee6d82b9e4846598020e39d5f052bef2669a7e7`,
`golem/core/optimisers/genetic/operators/{mutation,base_mutations}.py` and
`test/unit/optimizers/gp_operators/test_mutation.py` for the fresh candidate,
first available exchange and verifier retry rules. The 020 Rust
implementation defines seeded ordering, fresh node UIDs, graph edits,
equality, no-op detection and custom verifier behavior.

## Scenarios and acceptance

| ID | Observable requirement |
| --- | --- |
| FR1 | For a single-operation mutation, preserve node order, ordered parent links, shared ancestors, child lookup, roots, operation groups, parameters and extra content. Replaced nodes get the factory's content. Compare against 020 on branches, repeated links, direct edits, empty graphs, multiple roots and cycles. |
| FR2 | Each attempt isolates its mutable nodes from its parent, siblings and rejected attempts. Preserve every verifier edit and rejection, seeded draws, factory state, retries, unchanged candidates, invalidation of offspring fitness and parent lineage. Call custom verifiers even if no operation can be exchanged. |
| FR3 | Use compact indexed storage inside mutation. Avoid the intermediate whole-graph deep clone on ordinary single-root DAGs. Verify the optimized route directly, including a primary replacement and a shared ancestor. Keep the existing path available for unsupported shapes. |
