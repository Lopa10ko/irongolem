# Benchmark records

[Specification](spec.md) · [Plan](plan.md) · [Stage contract](contracts/benchmark.md)

| Record | Identity and evidence |
| --- | --- |
| Source pin | Dataset ID, primary source and corroborating archive hashes, recipe, class map, exact split hash, and group and class counts. The split lists canonical dataset row IDs. Row IDs resolve to source positions or to recording and window offsets. |
| Suite policy | Both source/split pins, graph catalogue, release binary, harness, dependency and host fingerprints, physical schedule, ordered starters, fit seed, clock limits, confirmation arms and reporting constants. |
| Physical search window | Dataset, trial, block and restart, seed, driver, origin, cutoff, cleanup and hash-linked supervisor and evaluation journals. Complete controls include the 60-second fifth-window checkpoint. |
| Shared search block | Five ordered physical window identities and terminal digests from one dataset and trial, starter choice and its CV vector, fold and policy hashes, and the provisional CV winner. Both confirmation arms point to this same block. |
| Shortlist outcome | Dataset, trial and arm, block digest, starter, candidate IDs in CV rank order, original CV ranks and vector digests, disagreement evidence, charged elapsed time, remaining allowance and terminal status. |
| Confirmation outcome | Shortlist and suite-wide shortlist receipt digests, same dataset/trial/arm identity, ordered fit and score events, on-time row-aligned reserve predictions, terminal timing and original selection or CV fallback. |
| Final selection | Both datasets, both starters, 20 shared provisional winners, 80 terminal policy trials and the search, shortlist and confirmation receipts that support all choices. |
| Refit, prediction and score | Final selection digest, per-graph terminal evidence, test row IDs, phase timestamps and result digests. Predictions are persisted for both datasets before reading labels. The scoring record preserves holdout group IDs. |

## Identity and counting

A physical search key is `(dataset, trial, block, restart)`, where
`block` is `shared`, `rust` or `golem`. Confirmation keys are
`(dataset, trial, arm)` with `arm` equal to `existing` or `diversity`.
Compare the two arms' shared block digests before allowing either to
read reserved rows. Each arm has its own evaluator, journals and clock.
Every key has one terminal outcome. Restarting a stage can verify a
terminal record and move to the next key.

One trial's shared block contributes 300 seconds to each confirmation
policy report and one measured block to physical totals. Per-trial
distinct graphs and CV vectors are unions over five windows. Search
counts retain reused fitness and distinguish it from root fits.
Confirmation evaluations and fits have their own totals. Equal-size
finished shortlists can be compared for reserve prediction diversity.
Incomplete shortlists keep their evaluation counts and missing slots.

## Data availability

Preparation reconstructs splits in isolation and writes three roots.
Runtime search sees only search features, labels and fold indices.
The global shortlist receipt authorizes restricted reserve access to
confirmation. The final selection authorizes refits on search plus
reserve. Both terminal refit records authorize opening holdout features.
Both saved prediction sets authorize opening holdout labels. All phase
artifacts bind the relevant input digests before advancing.
