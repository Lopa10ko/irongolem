# Blocked-promotions benchmark records

[Specification](spec.md) · [Plan](plan.md) · [Stage contract](contracts/benchmark.md)

| Record | Identity and evidence |
| --- | --- |
| Source pin | Ordered dataset key, archive and member digests, deterministic encoder, source row lineage, target and group identity, partition and fold rows, and class and group counts. [Index](../../benchmarks/010-blocked-promotions/data/sources.json) |
| Preparation | Resolved reserve root and file fingerprints, both staged holdout fingerprints and seal state. Only preparation is passed the holdout path. Source, suite, reserve and holdout roots are pairwise nonnested. |
| Suite policy | Profile `blocked_promotions`, margin string `"0.010"`, fixed order and seeds, pinned catalogue and runtime, binary and harness digests, worker and model thread counts. |
| Search window | `(dataset, trial, restart)`, arm `shared`, Rust driver, scheduled seed, 60-second grant, monotonic deadlines and cleanup, row-aligned CV scores, prediction vectors and journal digests. |
| Shortlist outcome | `(dataset, trial)`, five search digests, live starter receipt, provisional CV winner, ranks and graph and prediction identities for the original and final lists. Record whether an eligible below-margin vector exists, whether a candidate was substituted, its rank and the displaced graph, or why the list is retained. The final list has at most four graphs. Store the construction charge and remaining allowance. |
| Confirmation outcome | The normalized reserve root and split fingerprint, same shortlist and suite-wide shortlist receipt hashes, one bounded evaluator or terminal zero-fit status, reserve row IDs and access time, admissions, fits, valid on-time scores and terminal failures. |
| Decision pair | One reserve-only and one CV-gated choice for each shared confirmation digest. For each challenger, store exact CV and reserve comparisons, timing validity, selection eligibility and fallback status. Identify the blocked graph and next choice when applicable. |
| Frozen selection | All 20 shortlist outcomes, 20 shared confirmation outcomes, 40 rule decisions and both starters, bound to the policy and margin. |
| Development report | Binding to the frozen selection, per-trial status and decisions, scheduled and conditional denominators, descriptive mean and median reserve F1 and paired differences, shared search and fit counts and timing. |

A timing-valid blocked promotion requires a valid starter reserve score,
a reserve-only winner strictly below the threshold and a different
CV-gated graph. Timing violations, same choices and shared fallback
retain their terminal evidence. A confirmation may complete only a
prefix of the final list. Each admitted finalist consumes one fit attempt
and a late score stays outside selection.

The suite proceeds from preparation, through search and the global
shortlist receipt, to reserve confirmation, the final freeze and
development replay. A missing sibling shortlist blocks the reserve
transition for both datasets. A missing or changed decision blocks the
comparison. Both holdout files stay sealed after preparation and through
completion. The frozen selection authorizes development replay for
this profile.
