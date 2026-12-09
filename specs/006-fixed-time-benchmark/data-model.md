# Timed benchmark records

| Record | Fields and constraints |
| --- | --- |
| Source pin | Archive and member hashes, feature positions, source label map, retained row order, source and retained counts, and the assignment hash. Test and five validation lists partition the retained rows. |
| Suite pin | Driver policy and binary hashes, FEDOT and GOLEM revisions, host, catalogue, starters, dataset pins, seed order, CPU limits, 60-second budget and shutdown tolerance. |
| Run clock | Run ID, shared monotonic origin and deadline, process group identity, signal and reap events, elapsed phases, exit cause and validation status. |
| Evaluation event | Per-writer sequence, run and individual IDs, graph and lineage, stage, timestamp and payload digest where applicable. Individual IDs follow submission order. |
| Fold result | Fold and row-set hashes, model-fit state, outcome and labels when scored. Keep unknown root work explicit when an in-flight process is interrupted. |
| Completion | Unique individual ID with all five validated fold outcomes and finite pooled F1. Accept it for the timed endpoint when its validated timestamp is at or before the deadline. A fresh refit of a graph can add one completed individual and leaves its distinct graph count unchanged. |
| Terminal run | Event digests, valid on-time results, late and incomplete work, confirmed and unknown fits, winner or unavailable reason, and checkpoints at 15, 30, 45 and 60 seconds. |
| Frozen selection | Both best starters and all forty terminal records, each with its digest and winner or terminal reason. The receipt binds the suite pin, the parity records and split hashes. |
| Paired comparison | Dataset and seed, both timed records, differences in total and distinct evaluations, test F1 for both frozen winners and the starter, pair eligibility and all three F1 contrasts. |

Admission, fit work and completion are separate events. Publish a
single scored completion only after all folds validate. Preserve
earlier completions when later work is failed, partial or late.
The [contract](contracts/timed-benchmark.md) defines how replay handles
ties and reconstructs endpoints.
