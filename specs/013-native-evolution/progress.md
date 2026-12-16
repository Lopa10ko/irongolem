# Native evolution verification

On 2026-12-14 the orchestrator integrated the source review, Rust changes
and tests on top of the local 012 implementation. The review used the
[glossary](../../docs/GOLEM-GLOSSARY.md) and GOLEM 0.5.0 at
`2ee6d82b9e4846598020e39d5f052bef2669a7e7`. The available checkout had
no knowledge graph. No Python reference code or glossary entries changed.

## What changed

- Population extension updates archive and history without changing
  generation count or stagnation. It draws from the original population
  using the mutation operator's RNG and forces mutation only for that draw.
  Refilled individuals own independent graphs. Copies preserve shared
  parents and back edges. The default DAG verifier still rejects cycles.
- Selection and reproduction preserve UID insertion order and replace
  repeats in place. Previously `HashMap` iteration changed the next input
  to a seeded operator. Structure filtering also retains stable order.
- Unchanged crossover retries preserve both parents and their fitness
  after exhaustion. Keeping elites reserves a place for an incoming
  individual, even with an oversized archive.
- Generational inheritance remains the default. Steady-state inheritance
  selects among evaluated offspring and remaining parents before elitism.
  Callers constructing exhaustive `GPAlgorithmParameters` literals must
  supply `inheritance: Inheritance::Generational` or use the default
  update syntax. The builder exposes `with_inheritance`.
- CPU dispatch reuses a Rayon pool across populations. Separate dispatches
  own their own pools. The bounded evaluator accepts batches and the
  timed pilot retains one worker and one model thread.

## Failure analysis

Seven focused cases failed against the earlier library and passed after
the fixes. The existing minimum-valid-population case failed 6 times in
20 baseline processes. Stable UID ordering made it fail consistently.
The Rust default depth of five excluded addition on five-layer graphs
even though GOLEM allows ten. A focused regression first observed five
nodes instead of six. With the reference default of ten, the example
can grow. An explicit limit of five still prevents the addition. The
five reproduction attempts, minimum ratio and required ratio are unchanged.
The optimizer's separate starting depth still applies.

Across 20 fresh processes, the minimum-ratio case passed every time.
Each process also compared two complete ordered five-step graph traces
at a 0.5 evaluator success probability. All 20 printed the same digest
`342a2095835f714d` under Rust 1.85.0. This check covers the fixed fixture
and seeded operators. Other graph factories can use independent randomness.

## Verification

- All 194 active Rust unit cases passed in debug and release. The workspace
  also passed 16 pilot cases and the cache documentation example. It still
  has 17 ignored tests. The release pilot passed all 16 cases separately.
  Formatting and strict Clippy passed for the core, test support and bench.
- The [native example](../../crates/irongolem/examples/native_search.rs)
  produced a population of five from one graph, three real evolution
  steps and a two-node winner with both operations named `b`, in debug
  and release.
- The pinned Python checkout passed 34 generation, crossover, elitism
  and selection cases and 10 reproduction cases. The latter emitted
  300 warnings. A direct inheritance fixture matched the generational
  outcome `[5, 6, 7]`, steady-state outcome `[4, 3, 1]` and depth default.
- [Reproduction commands](quickstart.md) and
  local logs (`benchmarks/results/native-evolution/checks/`) include
  regression failures, repeated seeds and final checks.

## Convergence

The reviewer flagged cycle handling, avoidable graph cloning, exhaustive
parameter literals and the need for cross-process trace evidence. The
integrated changes address these points. Self-review scored 95/100.
The remaining limitations include untested independent random factories,
parameter-free adaptation, and GPU execution. Next, exercise the native
multi-objective optimizer against a small reference Pareto front with
ties, dominating solutions and evaluation failures. Keep fixed-time
experiments separate from this correctness test.
