# Implementation plan · Batched multi-objective evaluation

Base the change on the working tree at `48c83b4` through Spec 014.
Keep the dependency set, Rust 1.85 toolchain and Spec 012 scalar API.
The [spec](spec.md) defines the acceptance cases. The Python dispatcher
at [2ee6d82](https://github.com/aimclub/GOLEM/blob/2ee6d82b9e4846598020e39d5f052bef2669a7e7/golem/core/optimisers/genetic/evaluation.py)
separates scored individuals and resets its remote cache per population.
Cross-restart reuse follows the Rust contract in Spec 012.

1. Share the existing optimizer loop and reproduction attempts. Allow
   a borrowed, fallible batch evaluator to propagate a backend error.
   Preserve normal exhaustion as a stopping condition. Keep the existing
   graph, scored and scalar entry points source-compatible.
2. Keep the evaluator in the library. It owns either one reusable Rayon
   pool with an explicit worker count or a caller-supplied batch callback.
   Give pending graphs consecutive request IDs. Restore the graph using
   the configured adapter and keep the original individual and parent links.
   Run the same objective callbacks on CPU. Limit work per dispatch and
   check admission against the optimizer timer.
3. Reuse 012 request IDs, checked reply alignment and exact graph keys.
   Separate cache storage from the scalar payload. Bind vector entries
   to one workload and layout. Stage all replies before publishing fresh
   scores. A structural error fails the population. Ordinary score failures
   exclude one individual. The evaluator counts actual work across calls.
4. Send indexed graphs and ordered metric names to a mutable synchronous
   callback. A packing helper builds contiguous numeric node handles,
   graph-local parent/child pairs, offsets and IDs. A device adapter can
   produce one row-major score matrix. It owns the node encoding, device
   resources and synchronization. The CPU path pays no packing cost.
5. Exercise the [014 trace](../../benchmarks/014-native-multi-objective/data/reference.json)
   through both public optimizer entry points. Check one and two workers,
   reordered replies, split batches, five restarts, invalid vectors,
   retries, workload isolation and a backend interruption after startup.
   Recheck the workspace, reference and earlier benchmark fixtures.
   Keep the timed searches and the holdouts closed.

The current session owns the implementation, tests, documentation and
verification. Use [the quickstart](quickstart.md) for reproduction.
