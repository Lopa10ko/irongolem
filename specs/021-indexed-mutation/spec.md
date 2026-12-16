# Spec 021 · Indexed storage for mutation

## Scope and evidence

[Spec 020](../020-graph-equality/progress.md) attributed 18.3% of cold
eight-worker search time to cloning and 16.0% to changing an operation.
The maintainer chose a private representation for single-operation mutation
and a fresh two-build comparison. Test whether a candidate can be built
with less copying and lower complete-search time. Report memory separately,
including any increase. No changes to the public graph API, other operators,
selection, evaluation, device policy or [glossary](../../docs/GOLEM-GLOSSARY.md).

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
| FR4 | Pass focused and earlier regression checks and live preflight before timing. Require matched workloads, ordered scores, lineage, generation and archive histories, final quality, cache and GPU dispatch counts. Reject incomplete or mismatched runs. Preserve CPU default and the holdout seals. |
| FR5 | Record paired time and memory, stage timing boundaries, mean, median, per-setting variation, raw observations, provenance and reproduction steps. Report regressions and limitations. |

## Fixed comparison

Use the [019 workload](../019-search-profile/spec.md) and [020 controls](../020-graph-equality/spec.md).
The baseline is a fresh run of the final 020 build. Interleave it with 021
in fresh processes, alternating order across seeds, settings and backends.
Both builds get 18 settings × 4 backends × (1 warm-up + 5 measured seeds)
for 864 complete searches including 144 warm-ups. Verify 12 additional
preflight cases per build first. No exclusions beyond warm-ups and preflight.

The primary effect is the median of 360 matched 020 / 021 elapsed-time
ratios. Report no speed gain if it is at most one. Count a setting as
consistently faster with lower median time and at least four of five
paired wins. Compare peak RSS through search completion and live heap
at the same boundaries in MiB. Positive paired savings mean 020 used
more. Report zero or negative savings as such. Apply the 019 GPU rule.
Measurements on arithmetic graphs do not establish FEDOT fitting speed.
