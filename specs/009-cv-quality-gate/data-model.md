# CV quality gate benchmark records

[Specification](spec.md) · [Plan](plan.md) · [Stage contract](contracts/benchmark.md)

| Record | Identity and evidence |
| --- | --- |
| Source pin | Canonical download and member hashes, parser recipe, row mapping, class map, group definition and exact split/fold manifest hash. |
| Suite policy | Source index and split pins, `cv_margin = "0.010"`, dataset order, seeds, binary and harness digests, host, runtime, graph catalogue, starter order and time budgets. |
| Search window | `(dataset, trial, restart)`, physical arm `shared`, seed, clock and resource evidence, graph evaluations, row-aligned fold predictions and earliest pooled CV winner. |
| Shared shortlist | Dataset and trial, exactly five search-window digests, best starter and its live CV receipt, provisional CV winner, ordered graphs, exact vectors and score provenance, construction time and remaining allowance. |
| Shared confirmation | Dataset and trial, shortlist and global receipt hashes, one monotonic clock, per-finalist admissions, fit records and row-aligned reserve results, cutoff and fallback inputs. |
| Selection decision | Rule, shared confirmation hash, valid-timing status, selected graph and reason or unavailable outcome. Per-candidate evidence records CV and reserve F1 gaps, whether each margin condition passed, and whether the reserve-only winner was blocked. |
| Final receipt and score records | All 20 shortlist and confirmation outcomes, 40 rule outcomes and both starters; one refit set per dataset; selection-bound refits, saved predictions, scores, group IDs and access timestamps. |

A paired trial has two decision identities and one measured identity.
Both decisions refer to the same immutable terminal confirmation hash.
Count physical evaluations once, with separate policy attribution for
each rule. A shortlist can have fewer than four graphs and an evaluator
may complete only a prefix. Preserve fit and score counts independently.
A score that arrives after cutoff contributes to the terminal audit and
stays outside selection.

Preparation stages search, reserve and holdout bundles separately. The
shortlist receipt authorizes confirmation reserve reads. The final
selection receipt authorizes refit on search plus reserve. Both terminal
refit records authorize opening holdout features, and both saved
prediction sets authorize opening holdout labels.
