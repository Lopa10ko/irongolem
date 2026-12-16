# Run batched multi-objective evaluation

The [native example](../../crates/irongolem/examples/multi_objective.rs)
minimizes prediction error and node count for `2x² + 1`. Run from the
workspace root with Rust 1.85.0. Both commands use seed 42. The second
command repeats the same six generations five times and writes the work
counts to standard error.

```sh
set -e
out=$(mktemp -d)
cargo run --quiet --locked --release -p irongolem --example multi_objective > "$out/ordinary"
cargo run --quiet --locked --release -p irongolem --example multi_objective -- --batched > "$out/batched"
cmp "$out/ordinary" "$out/batched"
cat "$out/batched"
```

The example prints distinct chains. The [parity tests](../../irongolem-tests/tests/unit/optimizers/multi_objective/batched_multi.rs)
also compare ordered choices, scores, parent links, survivors and archive
IDs. The [verification record](progress.md) explains the two fixtures.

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
The [example](../../crates/irongolem/examples/multi_objective.rs) shows
the complete call. Bind an evaluator to the current scope and restart
with `.with_cache(&mut cache, &scope, restart)?`. A restart can reuse
only complete, finite results from a smaller restart number. Within a
restart, two pending individuals asking for the same graph both get
evaluated. An inherited valid score needs no request.

Use the same scope only if data, folds, objective code, seed, precision
and other inputs to the score are unchanged. Rust checks the scope and
the metric layout. It cannot infer whether two closures compute the
same function. Drop the cache to release its entries. Storage grows
with the number of distinct successful graphs.

Counts accumulate over the evaluator's lifetime. For completed populations
`requests = submitted + hits`. Failed rows are part of `submitted`.
Each requested individual has `evaluation_id` in its metadata. Hits also
carry `cache_source_restart` and `cache_source_id` from the first success.

## Connect a device backend

Use `MultiObjectiveEvaluator::external(&objective, limit, callback)`.
The mutable callback owns any device context and receives one
`MultiObjectiveBatch` per nonempty chunk of misses. It must finish the
batch before returning. Only the CPU path calls the objective's local
metric functions.

1. Use `batch.metric_names` and `batch.quality_count` to determine
   score columns. Convert the inputs with `batch.pack(encode)`.
   The encoder gets a complete `ConvertedNode`. Its returned `u32` handle
   must distinguish parameters as well as operation names.
2. Transfer the needed buffers to the device. `ids` contains one `u64`
   per graph. Slice `nodes` and `edges` using consecutive `u32` entries
   in `node_offsets` and `edge_offsets`. Each edge stores the graph-local
   parent and child indices. Parent order and shared nodes are preserved.
3. Return `batch.unpack(&completed_ids, &scores)` for a contiguous,
   row-major `f64` matrix. Each row must follow the declared column order.
   The rows themselves may arrive in any order. For an explicit per-graph
   failure, construct a `MultiObjectiveResult` with that ID and an `Err`.
4. Return a batch error if the requested device cannot run. A broken
   batch stops the search. Earlier completed populations stay intact.
   The optimizer checks its time budget before each dispatch. The
   callback must enforce any deadline inside its own work.

The `device` function in the parity tests demonstrates the buffer
contract on the host. A GPU runtime is unnecessary for these tests.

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
