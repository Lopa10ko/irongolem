# Run batched multi-objective evaluation

The [batch tests](../../irongolem-tests/tests/unit/optimizers/multi_objective/batched_multi.rs)
exercise the built-in CPU pool, external evaluators and asynchronous
queues. They compare selection, scores, parent links and archive order
with the [GOLEM reference](../014-native-multi-objective/quickstart.md).

## CPU and cache

Import `MultiObjectiveEvaluator` and `MultiObjectiveCache` from
`irongolem::golem::optimisers`. With a configured optimizer and objective,
the uncached call is

```rust
let mut evaluator = MultiObjectiveEvaluator::cpu(&objective, 2, 4)?;
let front = optimizer.optimise_batched(&mut evaluator)?;
let counts = evaluator.counts();
```

Here two Rayon workers share a pool across the search and process up to
four graphs per dispatch. This explicit pool replaces the dispatcher's
usual `n_jobs` setting. Both `Golem` and `EvoGraphOptimizer` support
`optimise_batched`. Use a fresh `EvoGraphOptimizer` per restart.

For deterministic workloads create one cache outside the restart loop.
Bind an evaluator to the current scope and restart with
`.with_cache(&mut cache, &scope, restart)?`. A restart can reuse
only complete, finite results from a smaller restart number. Within a
restart, two pending individuals asking for the same graph both get
evaluated. An inherited valid score needs no request.

Use the same scope only if data, folds, objective code, seed, precision
and other inputs to the score are unchanged. Rust checks the scope and
the metric layout. It cannot infer whether two closures compute the
same function. Drop the cache to release its entries.
Use `MultiObjectiveCache::bounded` to cap the number of entries.

Counts accumulate over the evaluator's lifetime. For completed populations
`requests = submitted + hits`. Failed rows are part of `submitted`.
Each requested individual has `evaluation_id` in its metadata. Hits also
carry `cache_source_restart` and `cache_source_id` from the first success.

## Connect an external evaluator

Use `MultiObjectiveEvaluator::external(&objective, limit, callback)`.
The callback receives one `MultiObjectiveBatch` per nonempty chunk of
misses. It must finish the batch before returning. Only the CPU path
calls the objective's local metric functions.

1. Use `batch.metric_names` and `batch.quality_count` to determine
   score columns. Read the graphs directly from `batch.requests` or use
   `batch.pack(encode)` for numeric buffers.
   The encoder gets a complete `ConvertedNode`. Its returned `u32` handle
   must distinguish parameters as well as operation names.
2. For packed graphs, `ids` contains one `u64` per graph. Slice `nodes` and
   `edges` using consecutive `u32` entries in `node_offsets` and `edge_offsets`.
   Each edge stores graph-local parent and child indices. Parent order
   and shared nodes are preserved.
3. Return `batch.unpack(&completed_ids, &scores)` for a contiguous,
   row-major `f64` matrix. Each row must follow the declared column order.
   The rows themselves may arrive in any order. For an explicit per-graph
   failure, construct a `MultiObjectiveResult` with that ID and an `Err`.
4. Return a batch error if the evaluator cannot run. A broken
   batch stops the search. Earlier completed populations stay intact.
   The optimizer checks its time budget before each dispatch. The
   callback must enforce any deadline inside its own work.

The `device` function in the parity tests demonstrates the buffer
contract on the host. A GPU runtime is unnecessary for these tests.

## Submit batches asynchronously

Implement [`AsyncBatchEvaluator`](../../crates/irongolem/src/golem/optimisers/evaluation/batch.rs)
and pass an empty queue to the evaluator.

```rust
let mut evaluator = MultiObjectiveEvaluator::asynchronous(&objective, 128, &mut queue)?;
let front = optimizer.optimise_batched(&mut evaluator)?;
```

The optimizer keeps at most two batches in flight. `submit` must copy
any borrowed data it needs after returning. A failed submission adds
nothing to the queue. `collect` consumes the oldest batch even on failure.
Results within that batch may arrive in any order. `pending` reports the
number of batches awaiting collection.

The optimizer drains the queue before selection and before adding scores
to the cache. If dispatch or collection fails, it drains the remaining
work and returns the original error. The
[queue tests](../../irongolem-tests/tests/unit/optimizers/multi_objective/batched_multi.rs)
cover failures, a short final batch and cache hits.

## Verify the integrated workspace

```sh
cargo test --locked -p irongolem-tests --test unit batched_multi
cargo test --locked -p irongolem-tests --test unit bounded_search
cargo test --locked --workspace -- --test-threads=1
cargo test --locked --release --workspace -- --test-threads=1
cargo fmt --all -- --check
cargo clippy --locked -p irongolem -p test-support -p irongolem-bench --all-targets -- -D warnings
RUSTDOCFLAGS="-D warnings" cargo doc --locked -p irongolem --no-deps
```

Use the [014 reference commands](../014-native-multi-objective/quickstart.md)
to regenerate the GOLEM fixture and check the process cutoffs. The
[013 commands](../013-native-evolution/quickstart.md) reproduce the
seeded graph trace. None of these commands requires holdout access.
