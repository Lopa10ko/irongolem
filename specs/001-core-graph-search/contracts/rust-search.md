# Rust search and evaluation contract

This is the public interface for the first feature. Graphs, individuals, fitness
and evaluation follow the [GOLEM glossary](../../../docs/GOLEM-GLOSSARY.md).

## Search entry point

Expose `irongolem::golem::optimisers::genetic::optimise_bounded`. It accepts an
ordered set of starting graphs, allowed operation names, a seed, limits on
evolution steps and evaluation attempts, a caller rule, and a batch evaluator.
Starting graphs use `ConvertedGraph`; the caller rule borrows that graph data.
The ordered population capacity is the count of supplied starting graphs.

The public entry point takes a slice of starting graphs and a borrowed
`SearchConfig` with `seed`, `max_generations`, `max_evaluations` and
`operations`. The report exposes `evolution_steps`, the evaluation counts,
each evaluation with its graph and parent ID, the ranked individual IDs
for each recorded generation, and `best()`.

It returns a run record with a stopping reason and the best successful
individual if one exists. Order all best-individual comparisons by
lower finite fitness first, then earliest submission. Fix the input order
before tournament sampling and use fresh seeded search state for every run.
This keeps repeated deterministic runs comparable after excluding timings
and generated node UIDs.

Verify every starting graph and generated graph against the default DAG
rules and the caller rule. Reject invalid graph input safely, including
duplicate edges and references outside the node table. To mutate an
individual, instantiate one internal node per node table entry, then
connect parents by index. A shared parent stays shared within that graph.
Independent graphs and history records are isolated from later mutations.

## Evolution and stopping

1. Evaluate the valid initial graphs up to the evaluation cap. The first
   generation contains the valid scores from that attempt.
2. Select parents with tournament selection. Use the existing single-node
   mutation on private graphs. Try at most one offspring per population
   slot per evolutionary step. Send valid, changed offspring up to the
   remaining evaluation cap.
3. Rank successful offspring and the surviving parents by fitness and the
   tie rule, keeping up to the starting population capacity. Both evaluated
   offspring and retained parents contribute to the history.
4. Report a stop when the attempt limit or generation limit is reached, when
   there are no valid starting graphs or no scored parents, or when an
   evolutionary step produces no valid changed offspring. A batch of failed
   offspring evaluations can leave scored parents available for a later step.

Each step increments the evolution counter once when offspring generation
begins. If two limits are met at the same boundary, report the evaluation
limit first. An empty set of admissible inputs has its own stopping reason.
Zero evaluation attempts allow validation and an empty result without a
callback. Zero evolution steps allow initial evaluation only.
When an evolutionary step produces no admissible changed graph, it counts
as an attempted step and the previous recorded generation remains the last.

## Batch evaluator

The core calls a synchronous callback with a slice of `EvaluationRequest`
values. Each request contains an individual ID and graph data. The callback
returns a vector of `EvaluationResult` values in any order. The CPU
reference function `evaluate_sequential` applies a caller-owned objective
to the graph data in submission order.

- Reserve one attempt per submitted individual before calling the evaluator.
- Reconcile against the request IDs. Missing or duplicate results fail that
  request. Discard unknown IDs and record them in the run diagnostics.
- A scorer failure, NaN, or either infinity produces a failed evaluation.
  Keep the reason in history. A failure result cannot enter the population.
- Score reuse is limited to retaining the same individual with the same
  graph and objective in that run. It consumes zero attempts.

This synchronous contract supplies the minimum seam for future FEDOT
and GPU evaluators. Those features can specify updated graphs, metadata
and scheduling once their workloads and source revisions are pinned.
