<!--
Sync impact report
- Version: 0.1.0 draft → 0.2.0 draft
- Added principle VI on glossary use and approval.
- The project agent guide and development workflow point to the glossary.
- Ratification is pending maintainer review.
-->

# irongolem Constitution

## Core Principles

### I. Behavior has a source

Every ported capability must name the Python revision, source, and fixture, test, or
consumer that establishes its observable behavior. When these disagree, record the
disagreement in the feature spec and decide which behavior irongolem will support.
Document an intentional difference with the affected caller, rationale, and regression
check before treating it as the Rust contract.

### II. The Rust core owns graph search

Framework behavior belongs in the library. Test support provides fixtures. The existing
Rust code can be reused, revised, or replaced against the accepted contracts. Keep graph
search independent of a particular AutoML application or model runtime. Model fitting,
domain conversion, and distribution must cross explicit interfaces where a consumer
needs them. Every new interface needs a caller or an acceptance scenario.

### III. Verify behavior through the normal entry point

Start each implementation slice with a failing check for the published behavior or an
existing check that already captures it. Verify deterministic cases with expected
outputs. Specify reproducibility and quality criteria before comparing stochastic search.
Cover invalid inputs, evaluation failures, and retry or concurrency behavior where the
contract includes them. Report ignored and placeholder tests separately from passes.

### IV. Measure speed at the same work and quality

A speedup claim must identify the baseline and workload, match the relevant search
budget and compute resources, and report solution quality and failed evaluations with
elapsed time. Measure graph and optimizer overhead independently from external fitting.
Measure conversion and callback cost when a consumer crosses the boundary. Publish the
configuration and raw measurements needed to repeat a reported comparison.

### V. Keep decisions and work in the repository

The orchestrator owns the specification, task dependencies, integration, and final
verification. Each implementation task must identify its contract, source evidence,
owned paths, and acceptance check. Each handoff must record the baseline, changes,
verification results, and blockers so another session can resume from disk. A task
counts as complete once its acceptance check passes on the integrated revision.

### VI. Use the GOLEM glossary

Read the [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md) when starting work on
irongolem. Use its existing terms and definitions in specifications, plans,
implementation, reviews, and subagent assignments. Adding an entry requires
the maintainer to request the addition and explicitly approve the proposed entry.

## Development constraints

The local Python reference is read-only. Select reference revisions explicitly and
record downstream dependency requirements separately. Project-wide behavioral coverage
is defined by the capability inventory and milestone specs. The project guide governs
the current deferred test areas until a milestone explicitly includes the relevant work.

## Development workflow

Use the [development workflow](../../docs/DEVELOPMENT-WORKFLOW.md) for phase transitions,
agent assignments, and handoffs. A feature must have a reviewed scope, a plan, and
verifiable tasks before implementation. Destination APIs, migration promises, and
performance targets belong in the feature that needs them.

## Governance

The maintainer owns product scope and compatibility choices that affect consumers.
The orchestrator owns routine implementation decisions within the agreed specification.
Record changes to these principles with their rationale and impact on active specs.
Use a major version for incompatible governance changes, a minor version for new or
expanded principles, and a patch version for wording corrections.

**Version**: 0.2.0 (draft) | **Ratification**: Pending | **Last Amended**: 2026-12-07
