# Implementation plan for the branching FEDOT benchmark

**Branch** `feat/port-golem-optimiser` · **Date** 2026-12-07 · [Specification](spec.md)

## Summary

First verify fitting and row alignment through the pinned FEDOT evaluator.
Then run paired Rust and GOLEM searches with a shared graph catalogue,
freeze all validation-selected outcomes, and score the chosen graphs on the
sealed Steel Plates holdout. The report compares each winner with the best
of the six starting pipelines.

The [planning probes](research.md) established fitting parity on a synthetic
fixture and the pinned Steel Plates development rows. The first implementation
checkpoint brings those checks through the production evaluator and the Rust
request boundary before running evolution on this workload.

## Technical context

| Item | Choice |
| --- | --- |
| Rust | Workspace Rust 2021 and Rust 1.85. Reuse `ConvertedGraph`, the bounded optimizer, the subprocess evaluator and existing JSON dependencies. |
| Python | The pinned FEDOT and GOLEM checkouts in the spec. The probes used Python 3.10 and scikit-learn 1.6.1. Use pinned FEDOT operations and the same fit seed in both paths. |
| Workload | Steel Plates Faults, 1,110 graph choices, six starters, one CPU evaluation worker and one model thread. Ten seed pairs, at most 60 attempts and nine evolution steps per run. |
| Storage | Separate development and sealed test partitions, the graph catalogue, raw search and scoring records, and a comparison report outside the source checkouts. |
| Verification | Direct FEDOT tests, live evaluator parity, catalogue checks, budget and holdout acceptance tests, and the 20 scheduled runs. |
| Performance | Preserve phase timings and the actual work at each paired checkpoint. Compare the configured drivers on this workload. |

## Design

### 1. Fit and score a DAG through the pinned operations

Extend the pilot evaluator with a DAG execution path. Restore and verify
the pipeline with the pinned FEDOT adapter and verifier. Evaluate it from
the root, saving each node's fit output and fitted operation once for that
individual. Predict in a separate traversal with features and row IDs.
Keep intermediate results within that individual and phase.

For a child with parents, use the pinned native parent order. Require
each output to contain the expected row IDs exactly once. Reorder the
row-aligned arrays before passing the outputs to the pinned legacy FEDOT
merger. During fitting, verify the aligned targets against the training
labels. During prediction, every input has an absent target. Give each
consumer private mutable data where FEDOT operations can change it. Use
the pinned `F1.metric` after prediction and restore the caller's RNG state
after each evaluation.

Check the five-node chain, the polynomial starter, independent branches,
and a shared-ancestor DAG against independent direct FEDOT calls. The
first acceptance checkpoint uses both synthetic rows and the frozen Steel
Plates development rows. Reproduce the shuffle failure and verify the
aligned feature matrix and predictions through the real request boundary
before launching a measured search.

### 2. Drive the same legal edits from both optimizers

Generate one catalogue of the 1,110 admissible graphs and their legal
one-edit neighbors. Share the catalogue bytes and fingerprint between the
drivers. During search each driver selects a parent, samples an edit
family uniformly among the available families, and samples a distinct
destination graph in that family uniformly. The four families are
operation replacement, insertion along an edge, node removal with
reconnection, and addition or removal of a branch at the root. The
[contract](contracts/benchmark.md) defines the branch edits and identity
rules. Keep crossover disabled in this workload.

Add a caller mutation hook and lineage field to the existing Rust bounded
optimizer. The existing public entry points continue to use their current
mutation path. The branching driver loads the catalogue once and uses its
local Rust RNG to choose offspring. In GOLEM, attach the same catalogue
policy as a native mutation callable and reuse the sequential dispatcher
and attempt accounting from the classification pilot. Apply one catalogue
edit per nominated parent. Carry the realized edit family on the returned
GOLEM graph as reporting metadata and record it with the child's
individual ID at dispatch. Both drivers retain their reference selection
and inheritance policies. Record the individuals they submit, retain
or reject.

### 3. Match budgets and freeze selection before scoring

Run the six starters in order before evolution and cap the dispatcher
before each submission. Count an ID once even if it fails. Check the
starter scores across drivers and seeds and recompute each winner from
the run's validation record. Persist a selection manifest covering the
20 scheduled run outcomes, the common best starter, and the source,
catalogue, split and run fingerprints.

Search commands receive only the development directory. Make the
branching evaluator's request endpoint search-only. After every run
is terminal, freeze the manifest and record its digest before the scoring
command is given the test files. The scorer validates the receipt,
refits the distinct frozen graphs on train plus validation, predicts on
test features, and only then loads test labels for scoring.

### 4. Compare gains and preserve the evidence

At each common attempt checkpoint, report the best validation F1 and
elapsed time when those results were available. Keep fit counts and
phase timings separate. Attach each winner's final F1 to its selection
record and subtract the frozen starter's score on the same rows. For the
paired 60-attempt cohort, report the mean test difference and the
prespecified class-stratified paired bootstrap interval. Include ties,
regressions and shorter or failed runs.

## Constitution check

| Principle | Design check |
| --- | --- |
| I. Behavior has a source | The pins and data fingerprint are in the spec. Direct-operation parity, row-alignment behavior and catalogue reachability are recorded in [research.md](research.md). |
| II. The Rust core owns graph search | The library owns selection, mutation dispatch, fitness ranking and limits. FEDOT conversion and fitting live in the pilot. |
| III. Verify through the normal entry point | The first implementation gate runs fixed DAGs through the real evaluator. Failure cases include malformed parent rows, a truncated batch and a changed selection record. |
| IV. Measure speed at the same work and quality | Compare common attempt counts with the same CPU allocation and report actual fits, quality and separate phase timings. |
| V. Keep decisions and work in the repository | [Tasks](tasks.md) name dependencies, owned paths and checks. [Progress](progress.md) records evidence and implementation status. |
| VI. Use the GOLEM glossary | The [glossary](../../docs/GOLEM-GLOSSARY.md) governs terms in this feature and its task assignments. |

## Project structure

| Path | Planned work |
| --- | --- |
| `benchmarks/fedot_pilot/{dag_evaluator.py,evaluator.py,test_dag_evaluator.py}` | Shared DAG fitting and prediction, row alignment and independent direct FEDOT checks |
| `benchmarks/fedot_pilot/{graph_catalogue.py,frozen_data.py,test_graph_catalogue.py,test_frozen_data.py}` | Versioned edit catalogue, Steel Plates preparation, and partition and graph checks |
| `crates/irongolem/src/golem/optimisers/genetic/{bounded.rs,mod.rs}`, `irongolem-tests/tests/unit/optimizers/bounded_search.rs` | Generic mutation hook and lineage, with existing budget and failure behavior preserved |
| `benchmarks/fedot_pilot/{main.rs,worker.py,baseline.py,test_baseline.py}` | Rust and GOLEM branching profiles, shared inputs, and matched attempt checks |
| `benchmarks/fedot_pilot/{branching_benchmark.py,test_branching_benchmark.py}` | Parity entry point, selection manifest, sealed scorer, and comparison and acceptance checks |

Follow the [quickstart](quickstart.md) for the sequence from parity to
the final comparison. Use the existing pilot entry points for the Wine
and Dry Bean regression checks.
