# Spec 013 · Native population evolution

## Why this follows the cache

A caller using the general Rust optimizer needs the full requested number
of generations and a choice of how individuals survive. The bounded FEDOT
pilot has its own search policy. Keep it unchanged. Follow the
[glossary](../../docs/GOLEM-GLOSSARY.md) and [program scope](../../docs/IRONGOLEM-SCOPE.md).

## User scenarios and acceptance

1. **P1. Start with one or five graphs.** With population size five and
   three requested generations, the history contains exactly three evolution
   steps in either case if no other stop condition fires. Zero requested
   steps produces none. Record the initial population, any extension, and
   final choices. Initial extension updates the archive and improvement
   flags without advancing generation or stagnation counters or resetting
   the stagnation clock. It can produce distinct verified graphs with the
   configured mutation probability at zero. That setting applies again
   during evolution. Refilling from copies must preserve independent graphs.
2. **P1. Reproduce a seeded population.** UID deduplication retains insertion
   order and replaces a repeated UID in its original position. A seeded
   reproduction fixture must agree across independent processes. Keep the
   failure and minimum population thresholds. The default maximum depth
   is 10 as in GOLEM 0.5.0 `optimization_parameters.py`. A five-layer
   graph may grow with the default and must stop at an explicit limit of
   five. Distinct individuals may have equal graphs.
3. **P1. Keep useful evaluations.** Retry a crossover which leaves both
   parents unchanged. Exhausting attempts returns the parents with original
   identity and fitness. When preserving the best, leave space for at least
   one new individual if available. Empty and singleton populations remain
   valid and the archive cannot inflate population size.
4. **P1. Select survivors.** Generational inheritance is the default.
   Steady-state inheritance considers new individuals first, adds previous
   individuals absent by UID and invokes the configured selection for the
   target size. Apply inheritance between reproduction and elitism.
   Selection must receive fitness already computed by the evaluator.

## Evidence and limits

The reference is [GOLEM 0.5.0 at 2ee6d82](https://github.com/aimclub/GOLEM/tree/2ee6d82b9e4846598020e39d5f052bef2669a7e7).
Use its `test/unit/optimizers/test_generation_count.py`, the tests in
`test/unit/optimizers/gp_operators/` for crossover, elitism, selection
and reproduction, and the operators in `golem/core/optimisers/genetic`.
Compare observable outcomes. UUID strings and the Python and Rust random
sequences may differ. Verify deterministic ordering, call counts and
population membership directly. This slice covers generational and
steady-state inheritance. Parameter-free adaptation stays deferred.
