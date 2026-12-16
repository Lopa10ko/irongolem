# Finalist benchmark command and record contract

## Suite commands

The planned `benchmarks/fedot_pilot/finalist_benchmark.py` entry point
provides the following stages. The [quickstart](../quickstart.md)
composes them with the existing Rust and FEDOT parity commands.

| Command | Inputs and acceptance |
| --- | --- |
| `prepare` | Takes archive directory, pins, release binary, empty suite directory, and separate reserve and holdout roots. Verifies the split pins, materializes and verifies `graph-catalogue.json`, and writes metadata and search files. |
| `search`, `audit-search` | Run a prescribed paired trial or audit through a specified trial, using the suite policy. Verify starter receipts, arm order, pins and exclusive execution before admitting work. `search` starts five windows per policy on both datasets. |
| `freeze-shortlists` | Replays all 300 terminal search windows and builds 20 charged shortlist outcomes, then writes the global shortlist receipt once. Requires both dataset search audits. |
| `confirm`, `audit-confirm` | Take the global shortlist receipt and reserve root. Run a prescribed trial or audit confirmations through a trial. A changed or missing record blocks reserve access on either dataset. |
| `freeze` | Revalidates all phases. Writes the final suite selection and receipt once. Contains both starter and provisional CV choices as well as all timed policy outcomes. |
| `score`, `compare` | Score reads the two sealed roots under the final phase gates. Compare uses the saved, verified results and reports mean and median F1 and evaluation counts. |

Every measured command receives explicit suite and pin paths. Only
preparation receives archive paths. `search` and the parity tools
receive search paths. `confirm` receives reserve paths and `score` is
the first measured consumer with holdout paths. A completed window
cannot be silently replaced by rerunning its identity.

## Deadline and shortlist rules

Use 60, 90 and an allowance of up to 30 seconds as assigned by the
suite policy. Validate the full identity, seed and budget against
the policy at the supervisor and driver. At cutoff stop admitting
work, interrupt in-flight work and replay completed events.
Reuse the [fixed-time cutoff contract](../../006-fixed-time-benchmark/contracts/timed-benchmark.md).
Start the confirmation deadline with `30_000_000_000 − shortlist_ns`
nanoseconds remaining. A nonpositive remainder yields a recorded
fallback without starting the evaluator.

Sort on-time CV evaluations by descending pooled weighted F1, then
ascending restart and submission order. Choose the first graph per
exact prediction vector, exclude the starter's vector from challenger
slots and keep up to three challengers. Confirm the best starter first
and the challengers in that order. A valid score at cutoff is eligible.
When the starter has a valid score, choose the highest reserved F1,
with ties going to the starter and then to the earliest challenger.
When the starter lacks a valid score, use the frozen provisional CV
winner if available. In all cases retain failed, interrupted and late
outcomes and their work counts.

## Scoring and reporting

Complete both datasets' final refits before opening either holdout
feature file. Persist both prediction sets before opening either
holdout label file. The receipt binds the original choices even if a
refit or prediction fails. Replay per-trial totals, exact graph and
prediction vector unions, and separate confirmation completions. Use
paired trial differences for both mean and median. For a complete
cohort of ten pairs, apply the two-sided adjusted bootstrap from the
[specification](../spec.md) to the three primary contrasts per dataset.
The same held-out group draws are used for every graph and contrast
within each dataset. Score availability is reported per contrast.
