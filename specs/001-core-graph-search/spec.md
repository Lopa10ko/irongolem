# Feature Specification: Core graph search

**Branch** `feat/port-golem-optimiser`

**Created** 2026-12-07  
**Status** Scope agreed on 2026-12-07.

A Rust caller can optimize a graph with one objective, inspect the outcome, and
measure the cost of search. This is the first slice of the
[irongolem program](../../docs/IRONGOLEM-SCOPE.md). Terms are defined in the
[GOLEM glossary](../../docs/GOLEM-GLOSSARY.md).

## Clarifications

### Session 2026-12-07

- Agreed sequence. Demonstrate and benchmark the standalone Rust search first.
  Then run one real FEDOT pipeline search against a pinned snapshot of the
  1.0.0 refactor, with Rust search and the Python pipeline fitter and scorer.
- Benchmark reference. Use GOLEM 0.5.0 source at
  [`2ee6d82b9e48`](https://github.com/aimclub/GOLEM/tree/2ee6d82b9e4846598020e39d5f052bef2669a7e7)
  and verify the original fixture against it.

## User Scenarios & Testing

### User Story 1 - Run a bounded graph search (P1)

A caller supplies candidate graphs, validation rules, an objective, and a search
budget. The optimizer returns the best valid candidate and a run record. A
controlled fixture uses a small operation catalogue and an inexpensive objective
whose expected winner can be calculated independently.

1. **Given** a connected DAG whose branches share a parent, **when** the caller
   inspects it and evaluates its structure, **then** the edge list preserves
   parent-to-child direction and both branches refer to the same parent.
2. **Given** fixed starting graphs and two allowed evolutionary steps,
   **when** the search generates, verifies and evaluates candidates,
   **then** the returned graph is valid and its fitness matches the best successful
   observation in the run record. In the controlled fixture it improves on the best
   starting fitness.
3. **Given** the same starting graphs, seed, configuration, and deterministic
   evaluator in sequential execution, **when** the caller repeats the run,
   **then** the candidate trace, scores and final choice match after excluding
   generated IDs and timing fields.

### User Story 2 - Supply domain evaluation and inspect failures (P2)

A caller evaluates a collection of candidates with a domain-specific scorer. The
run exposes evaluation outcomes by candidate, allowing the caller to distinguish
an unsuccessful candidate from a valid low score.

1. **Given** a graph with a shared parent and supported operation parameters,
   **when** the caller converts it to the search representation and restores it
   through the test domain adapter, **then** nodes, parameters and edge
   relationships survive the round trip, including the shared parent.
2. **Given** a group with successful and failed evaluations,
   **when** the results are returned in a different order than the inputs,
   **then** the optimizer applies each result by candidate identity and uses
   only successful scores for ranking.
3. **Given** that the evaluator fails for every candidate before a valid
   candidate can be found, **when** the configured attempt budget is reached,
   **then** the caller receives an explicit unsuccessful outcome with the
   evaluation counters.
4. **Given** that an unmodified scored candidate survives into the next
   generation with the same objective, **when** the next population is scored,
   **then** the run reuses that score and records the reuse without consuming
   another evaluation attempt.

### User Story 3 - Reproduce a Python comparison (P3)

A maintainer can rerun a small comparison using the pinned Python reference and
release-mode Rust on the same host.

1. **Given** the same fixed graph fixtures and candidate trace,
   **when** both implementations run the designated reference checks,
   **then** the report shows any difference and links to the requirement or
   approved behavior change that explains it.
2. **Given** the same cheap objective, start population, constraints and budget,
   **when** both implementations run repeated seeded search,
   **then** the report includes search time, evaluation outcomes and solution
   quality for each implementation and records the parameters needed to rerun it.

### Edge Cases

- Empty graphs, self-loops, cycles, and disconnected graphs fail the search's
  default DAG validation. A valid single-node graph and a connected graph with
  multiple roots are supported by the default rules. Individual callers may
  require exactly one root.
- The fixture covers the GOLEM convention that deleting with `single`
  reconnects the deleted node's parents only when that node had one child.
- Invalid seeds and invalid offspring cannot enter the ranked population.
  When an evaluation fails or returns a non-finite score, the run records
  the failure and continues within its budget when it can.
- If initial evaluation leaves no valid scored individual, the run stops
  with an unsuccessful outcome. Selection requires a scored population.
- Equal finite scores use a documented deterministic tie rule. A candidate
  with missing or duplicate results in a batch receives a failed outcome.
  Results with unknown IDs are reported and discarded.
- If an evaluation batch does not fit the remaining budget, the optimizer
  limits the submitted work. Zero available evaluations yield an explicit
  outcome when there is no valid scored candidate.

## Requirements

### Functional Requirements

| ID | Requirement | Acceptance evidence |
| --- | --- | --- |
| FR-001 | The caller MUST be able to create and inspect a directed graph, including operation names, supported parameters, shared parents and edges. | Story 1.1 and Story 2.1 |
| FR-002 | The core MUST expose graph validation with default DAG rules and caller-supplied constraints. An invalid candidate MUST be excluded before evaluation. | Story 1.2 and invalid-graph fixtures |
| FR-003 | The core MUST support at least one selection rule and one graph-changing operator in a bounded evolutionary run. The search MUST leave the caller's starting graphs intact. | Story 1.2, including checks on the original graphs after the run |
| FR-004 | The evaluator MUST accept a collection of candidates and associate success or failure with each candidate. The feature MUST provide a sequential execution path and exercise a batch scorer with reordered results in a fixture. | Story 2.2 and duplicate-result fixture |
| FR-005 | The optimizer MUST prefer lower finite objective scores and preserve the best valid observation across generations. It MUST return an explicit outcome if it has no valid score. | Stories 1.2 and 2.3, tie and non-finite fixtures |
| FR-006 | The search MUST enforce generation and evaluation-attempt limits. The run record MUST include the stopping reason and counts for attempted, successful, failed and reused evaluations. | Story 2.4 and budget, failure and short-batch fixtures |
| FR-007 | The caller MUST be able to inspect candidate scores, winning graph and the search steps that led to it. Repeated seeded sequential runs with a deterministic evaluator MUST produce the same normalized result. | Story 1.3 |
| FR-008 | Conversion between the search graph and a test domain type MUST preserve the supported operation and edge semantics. The same evaluation contract MUST accommodate a caller-owned scorer without importing its model-fitting code into the search library. | Stories 2.1 and 2.2 |
| FR-009 | The benchmark MUST record the Python reference, compiler and runtime versions, host, release build, seed list, workload, limits and raw outcomes. | Stories 3.1 and 3.2 and an independently rerunnable command |

### Key Entities

- **Graph** — operation nodes, their configuration and directed dependencies.
- **Candidate** — a graph associated with an identity, evaluation state and lineage.
- **Evaluation result** — candidate identity and either a finite objective score
  or a failure. Later consumer specs can add graph updates and metadata contracts.
- **Run record** — population and fitness observations, outcome counters, best
  valid candidate and stopping reason.

## Success Criteria

### Measurable Outcomes

- **SC-001** Every reference fixture passes or has an explicitly approved
  difference with a test for the Rust outcome. The acceptance run returns the
  expected winner through the public Rust entry point.
- **SC-002** Two runs of each deterministic test seed produce the same normalized
  candidate and outcome trace. No run exceeds its configured limits.
- **SC-003** Adverse-input fixtures cover graph rejection, score failure,
  reordered and duplicate results, and exhaustion without a valid score.
- **SC-004** A benchmark reports repeated wall-time and fitness measurements plus
  evaluation counts for both implementations. The first run establishes the
  baseline for setting a later speed and quality target.

## Assumptions

- The glossary and original fixture use the clean GOLEM 0.4.2 reference at
  [`ae07c3046c6d`](https://github.com/aimclub/GOLEM/tree/ae07c3046c6d1c320382fb160b1be80429938f39).
  Objective ordering, graph rules and candidate evaluation have source entry
  points in the [glossary](../../docs/GOLEM-GLOSSARY.md). Rust-specific storage,
  ownership and dispatch choices belong in the plan.
- Proposed Rust behavior includes finite-score ranking with explicit failure
  outcomes and strict attempt limits. Reference differences observed in the
  fixtures will be recorded before implementation. For example, Python GOLEM's
  multiprocessing fallback may retry failed work without its time limit.
- This feature covers single-objective search with a minimal operator set and
  a CPU reference path. GPU execution, broader operator coverage, adaptive
  search, and compatibility with a pinned snapshot of the FEDOT 1.0.0
  refactor each need their own acceptance tests in later specs. The consumer
  spec will record the GOLEM dependency for the chosen FEDOT snapshot.
