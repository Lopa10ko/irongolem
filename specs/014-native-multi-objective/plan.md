# Implementation plan · Multi-objective search

This change builds on 001 and 013 at local HEAD 48c83b4 with the existing
uncommitted milestones. The Rust library owns all search and fitness logic.
Use the [spec](spec.md), pinned [reference cases](../../benchmarks/014-native-multi-objective/data/reference.json)
and [verification steps](quickstart.md).

1. In the native objective, order the metric names once and use that order
   during evaluation and improvement tracking. Retain the scalar closure API
   and support explicit metric failures. Reject incomplete weighted vectors
   in fitness, selection and the archive.
2. In the Pareto front, reject dominated candidates, retain the remaining
   members in sorted order and insert before exact score ties. Apply the
   cap after considering the incoming point. Use individual UID similarity
   by default and the generation keeper's stronger comparison for history.
3. Compute SPEA2 strengths and distances from borrowed fitness vectors.
   Use squared Euclidean distances on the weighted scores. The raw rank is
   the sum of the strengths of all dominators. For a short front, add
   1 / (2 + kth squared distance), breaking ties by input order. For an
   oversized front, repeatedly remove the lexicographically smallest sorted
   list of active neighbor distances, with the earliest index removed first
   on ties. Preserve the order of survivors.
4. Bind the mode to the declared objective before constructing operators.
   Default to SPEA2 for multiple objectives, preserving explicit selectors.
   Expose scored results and derive graph-only results from the same run.
   Preserve Spec 013 generation accounting, CPU workers and inheritance.
5. Exercise the normal Rust entry points with a deterministic workload.
   Check the ordered final front, history and selected survivor identities,
   including a new graph and a discarded failure. Compare with the pinned
   reference and audit prior specs using their offline regression suites.

## Evidence and limits

The reference is the clean GOLEM 0.5.0 commit named in the specification.
The independent reference assignment owns the replay script and JSON. The
orchestrator owns the Rust implementation, tests, integration and documents.
No timing or generalization claim follows from these deterministic tests.
Do not rerun searches on the earlier sealed datasets or change their policies.
