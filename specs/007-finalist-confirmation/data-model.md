# Finalist confirmation records

[Specification](spec.md) · [Plan](plan.md) · [Command and record contract](contracts/finalist-benchmark.md)

| Record | Identity and evidence |
| --- | --- |
| Source pin | Dataset ID, archive and member hashes, source row mapping, predictor recipe, group rule, class map and exact split hash. |
| Suite policy | Source pins, host and dependency versions, driver and binary digests, catalogue digest, seed schedule, cutoff lengths, fit seed and fixed scoring rules. |
| Search window | Dataset, policy, trial and restart, seed, clock origin and cutoff, terminal status, journal digests, completed evaluations and checkpoints. A checkpoint is reconstructed from that window's on-time event prefix. |
| Trial shortlist | Dataset and trial, five source window digests, provisional CV winner, best starter, ranked challenger IDs with row-aligned prediction vector digests, timed construction and remaining allowance, and terminal status. |
| Confirmation outcome | Shortlist receipt, budget remainder, ordered fit and scoring events, valid scores with completion times, effective winner or recorded CV fallback, and cleanup evidence. |
| Suite selection | All 300 search-window records, 20 shortlist and confirmation outcomes, 60 terminal policy-trial outcomes, both starters, effective winners and provisional winners, bound to source and partition hashes. |
| Refits, predictions and scores | Final selection hash, separate phase receipts, row IDs, per-graph status and predictions; held-out targets and group IDs are read and validated during the final score phase. |

Every complete CV evaluation contains valid predictions for all five
folds. Pool labels by original source row ID. The authoritative ranking
uses pooled weighted F1, restart order and submission order. Preserve
full labels where needed to compare vectors exactly even when storing
a digest. An invalid evaluation or reused fitness contributes no
completed fit. Successful repeat evaluations contribute to the total,
and distinct counts use a union across the trial's five windows.

The preparation process verifies splits before writing the search
bundle and external sealed partitions. A global shortlist receipt
authorizes reading the reserved dataset. A separate suite selection
receipt authorizes final refits on all development rows. The final
refit receipts authorize holdout features for both datasets, and the
prediction receipts authorize holdout labels. Each downstream stage
verifies the binding digests again.
