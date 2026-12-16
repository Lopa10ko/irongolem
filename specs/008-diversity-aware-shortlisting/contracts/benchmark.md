# Diversity-aware shortlist benchmark contract

Extend `benchmarks/fedot_pilot/finalist_benchmark.py` with the 008 profile.
`--pins` selects the expected profile. The suite, manifest, supervisor,
and drivers must all agree on the profile. The 007 profile keeps its
existing CLI, policy identities and result format.

| Stage | Required inputs and result |
| --- | --- |
| `prepare` | Source directory, 008 pins, release binary, fresh suite and disjoint reserve and holdout roots. Verifies both datasets and creates the pinned policy and search bundles. |
| `search --trial` | Suite, pins, binary, pinned FEDOT and GOLEM roots. Checks live parity and exclusive timing. Runs 15 windows per dataset in a paired trial. Later trials require the trial 1 audit. |
| `audit-search --through-trial` | Replays timed evidence, actual ordering and work counts. Through trial 1 requires 30 windows and both parity and starter receipts. Through trial 10 requires all 300 physical windows. |
| `freeze-shortlists` | Verifies the complete search audit. Runs 40 separately charged constructions from 20 shared blocks. Writes one immutable global receipt binding every shortlist outcome. |
| `confirm --trial` | Takes the reserve root and pinned runtime. Verifies the global receipt before either dataset's reserve files are opened. Executes each arm with its own remaining allowance. Later trials require all four trial 1 confirmations to be audited. |
| `audit-confirm --through-trial` | Replays winners, fallback, fit work, reserved row alignment and timed ordering. Through trial 1 requires four valid timing records. Through trial 10 requires 40 terminal outcomes. |
| `freeze` | Replays both full audits and freezes both starters, shared provisional winners and all 80 timed policy-trial outcomes. |
| `score`, `compare` | Score takes the two external roots after freeze and enforces both read barriers. Compare reads saved evidence and reports paired F1, diversity, evaluation counts and reliability. |

A single exclusive lock covers measured search, shortlist construction,
confirmation and process-group release. Roots, hashes, identities and
phase receipts are checked again at each transition. Only `prepare`
receives the original source paths. Parity and measured search receive
search paths. Only `confirm` and `score` receive reserve paths. Only
`score` receives the holdout path.

## Timing and selection

Use the [existing cutoff contract](../../006-fixed-time-benchmark/contracts/timed-benchmark.md).
Preserve admitted work strictly before the deadline and valid completed
results through it. Release each process group within 2.000 seconds,
escalating after 250 ms when required. For each confirmation key, set
its remaining launch-to-deadline interval to `30_000_000_000 − charged_ns`.
Record construction and confirmation startup as charged time. A missing
complete shortlist or a nonpositive remainder skips the confirmation
launch and records the contractual fallback. Time left in that key
expires with it. Run the existing and diversity arms in separate
processes, including when both shortlists select identical graphs.

For diversity, use the common CV ranking and exact vector representatives
from the [specification](../spec.md#shortlist-and-confirmation-rules).
Compare integer disagreement counts on the same row set. These counts
have the same order as disagreement fractions and yield exact ties.
Keep the top challenger, choose up to two by maximizing minimum
pairwise disagreements, break ties by CV rank, then restore CV order
for both confirmation execution and score ties. Only an on-time score
for the starter allows reserve F1 selection. A confirmation fallback
uses the shared provisional CV winner.

## Holdout and report

Require both datasets' final terminal refit records before reading
features and both datasets' saved predictions before reading labels.
Reject missing, changed or cross-arm evidence before data access. A
failed refit retains the original frozen choice and an unavailable
holdout score. Recompute the original choices, work records, prediction counts,
paired contrasts and intervals from the underlying evidence. The
family-wise adjustment covers eight contrasts across two datasets.
