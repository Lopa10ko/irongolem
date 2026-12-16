# Implementation plan for the Rust search policy

**Branch** `feat/port-golem-optimiser` · **Date** 2026-12-08 · [Specification](spec.md)

## Summary

Add an opt-in Rust bounded search that schedules distinct graphs from the
existing branching catalogue. Give both irongolem and native GOLEM 300 FEDOT
root model fits per run. Use the same frozen development folds and the same
two sealed holdouts to measure each Rust winner against its paired GOLEM
winner and the best starter.

## Technical context

| Item | Pin or constraint |
| --- | --- |
| Rust | Workspace Rust 1.85, Cargo.lock, release `fedot_pilot` binary. |
| Evaluator | Python 3.10, scikit-learn 1.6.1 and FEDOT `d1875e7a1ba49c94d13c51d97ec78829bf459ca8`. Record the installed dependency versions, including NumPy. |
| Baseline | Existing unmodified native GOLEM 0.5.0 policy at `2ee6d82b9e4846598020e39d5f052bef2669a7e7`. |
| Workload | 1,110-graph catalogue at SHA-256 `bd0afb95942f9339d20b9603f7fb3e3520710ae6890ffc6b602f54f15baf5092`, six ordered starters, population six, nine steps, 60 submissions and five fits per submission. |
| Compute | One host, one CPU evaluation worker and one model thread per run, fit seed 42. Run pairs serially, Rust first on odd seeds and GOLEM first on even seeds. |
| Scale | Two datasets, ten paired search seeds each and 40 measured runs. A full schedule uses 12,000 search root fits. Count parity, fixtures and final refits separately. |
| Storage | Index-only [pins](../../benchmarks/005-rust-search-policy/data/). Write run records under `benchmarks/results/fedot-rust-search-policy/` and stage sealed test features and labels outside the suite. |

## Constitution check

| Principle | Design and acceptance |
| --- | --- |
| I. Behavior has a source | Reuse the pinned catalogue and FEDOT objective. Record Rust distinct submission as an intentional policy change and exercise it beside the legacy entry points. |
| II. Rust owns graph search | The library owns candidate eligibility, selection, mutation scheduling, inheritance and termination. The example passes a finite graph space and calls the existing evaluator. |
| III. Verify normal entry points | Start with deterministic search fixtures, then check live fold parity and the release driver at seed 1 on each dataset. |
| IV. Measure speed at the same work and quality | Match both charged and confirmed fits, reconcile failures, time search and fitting phases, and evaluate both frozen test contrasts. |
| V. Keep decisions and work in the repository | [Tasks](tasks.md) name dependencies, paths and gates. Persist each gate's results against the actual revisions before proceeding. |
| VI. Use the GOLEM glossary | Use the existing terms for graph, fitness, individual, selection, mutation, inheritance and lineage. [Glossary](../../docs/GOLEM-GLOSSARY.md) |

## Phase 0. Dataset and fold pins

| Dataset | Input | Development | Sealed test | Validation fold sizes |
| --- | --- | ---: | ---: | --- |
| Vertebral Column | Five numeric measurements, three patient classes | 248 | 62 | 50, 50, 50, 49, 49 |
| Waveform Version 1 | 21 noisy numeric measurements, three generated waveform classes | 4,001 | 999 | 800, 800, 801, 801, 799 |

The [source manifest](../../benchmarks/005-rust-search-policy/data/sources.json) records the UCI archive, member, decoded
payload and fold SHA-256 digests, the exact columns and the class mapping. Both
published sources supply one patient or generated example per row. Use rows as
test units. The preflight checked exact feature duplicates after column
selection, finite values, one assignment per row and all classes in every
partition. Dataset choice and split provenance are in [research.md](research.md).

Extend `cv_data.py` to validate the allowlisted pin set and prepare both
datasets using the existing `write_sealed_split`. Use the committed row lists
as inputs. Keep the existing JSON assignment schema and bind the chosen suite
to its source manifest digest. Read the correct pins by dataset ID inside
`cv_folds`, so both existing drivers can share the workload loader. For
Waveform, verify the ZIP and its pinned `.Z` member before decoding it with
`gzip -dc`, then verify the decoded bytes. Pin source row IDs before slicing.
Keep raw archives with the preparation process and stage both test partitions
outside the suite before running parity or search.

## Phase 1. Rust search and benchmark interfaces

### Indexed graph space and bounded search

- Add an opt-in entry point in `bounded.rs`. Accept ordered borrowed graph
  records, ordered mutation families with destination indices, and starter
  indices. Reuse the existing evaluation ledger, fitness comparison and
  inheritance. The catalogue adapter in `main.rs` maps the existing sorted
  graph IDs to contiguous indices once and retains their original IDs for
  reporting. At load time validate unique starters, destination bounds and
  family order. The existing caller verifier remains the final dispatch guard.
- Keep a run-local set of submitted graph indices, backed by a boolean
  vector sized to the catalogue. Record a destination as submitted as soon
  as it joins the current batch, before the next selection. A failed
  evaluation keeps that destination occupied. Clone graph data for the
  planned dispatches and retain the parent individual ID, generation and
  mutation family for each child.
- For each child, filter the current population to successful individuals
  with at least one unused admissible destination. If that pool is empty,
  use successful individuals outside the population in submission order.
  Run the existing seeded tournament over the eligible pool, then sample
  uniformly among eligible mutation families and destinations within the
  selected family, in catalogue order. Use the existing seeded generator.
  The same destination can occur in two mutation families and is still
  submitted once.
- Fill up to six slots before each batch is sent, subject to remaining
  work. Newly evaluated offspring can contribute parents from the next
  step. If all eligible parents are exhausted, send any already assembled
  offspring, then record exhaustion if no scored parent can extend the
  search. Preserve the observed ledger and mark a short run ineligible for
  the primary endpoint.
- Expose the feature as `--search-policy distinct-v1` on the Rust CV driver.
  Keep the existing baseline policy, FEDOT evaluator and Python worker
  protocol. The new core entry point takes graphs and fitness results
  independently of FEDOT and contains no dataset or backend settings.

### Policy pin and selection receipt

During `prepare`, record the Rust binary SHA-256, policy identifier, source
manifest and catalogue digests, schedule and fixed search settings in
`policy.json`. Bind its digest to both development manifests and verify the
binary against it before each Rust launch. Record the observed policy in
each Rust run. GOLEM shares the suite digest and reports the native policy.
Extend `cv_benchmark.py` to reject a run or freeze if its policy, workload,
terminal outcome or environment conflicts with the pins. Keep the run
validator's independent lineage, fold scoring and fit accounting checks.

Keep the existing cross-dataset freeze and score phases. Bind the policy
digest, 40 run digests, both starter choices and each terminal outcome
before starting any refits. Complete both sets of refit records before
opening either test feature file. Persist both prediction sets before
opening either label file. Score the frozen choices and retain missing
scores with their causes.

### Reporting

For each dataset and seed, compute Rust minus the paired GOLEM winner
and Rust minus the best starter on the same held-out rows. Reuse the
paired bootstrap machinery in `cv_benchmark.py`, applying the same
resampled seeds and rows to both differences. A reliable win requires
the complete matched cohort and all four 1.25th-percentile lower bounds
above zero. See the [benchmark contract](contracts/benchmark.md).

Report distinct graphs and filtered edits, reused fitness, root and node
fit counts, failures, best pooled F1, and timings at 30, 60, 120, 180,
240 and 300 charged slots. A filtered edit count counts inspections
excluded by the submitted set. Keep operator and selection time separate
from worker fit, score and exchange time. Compare elapsed time when
both paths have the same confirmed fit count and the recorded prefixes
end at complete batches.

## Code paths and execution order

| Slice | Owned paths | Gate |
| --- | --- | --- |
| Development workload | `benchmarks/fedot_pilot/cv_data.py`, `test_cv_data.py` | Reproduce both index files byte-for-byte, verify class coverage and keep test partitions outside the search suite. |
| Rust policy | `crates/irongolem/src/golem/optimisers/genetic/{bounded.rs,mod.rs}`, `irongolem-tests/tests/unit/optimizers/bounded_search.rs` | A deterministic fixture reaches 60 distinct dispatches and 300 recorded fixture fits with both duplicate and fallback paths exercised. |
| Driver and parity | `benchmarks/fedot_pilot/{main.rs,cv.rs,baseline.py,test_cv_evaluator.py}` | Release entry points validate identical folds and starter fitness. Direct FEDOT agrees on row-aligned labels, root matrix digests and pooled F1. |
| Freeze, score and report | `benchmarks/fedot_pilot/{cv_benchmark.py,test_cv_benchmark.py}` | Fixture tests cover tampering, phase order, incomplete cohorts and each contrast. |
| Live schedule | `benchmarks/results/fedot-rust-search-policy/` | Pass live parity on both datasets, then run one seed 1 pair on each. Verify 300 charged and 300 confirmed fits per side before running seeds 2–10. Freeze and score both datasets together. |

Use the [quickstart](quickstart.md) for the phase commands and [tasks](tasks.md)
for dependency order. A seed 1 pair that passes becomes part of the 40-run
schedule. A repair that changes the policy, build or workload invalidates
earlier runs under that pin. Preserve those records and restart the paired
schedule while both tests are sealed. The final acceptance review must use
the integrated revision and report any unavailable claim.
