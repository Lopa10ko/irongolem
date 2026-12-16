# Use asynchronous evaluation

The [batch interface](../../crates/irongolem/src/golem/optimisers/evaluation/batch.rs)
is available on every platform. The [Metal implementation](../../crates/irongolem/src/golem/optimisers/evaluation/metal/runtime/pipeline.rs)
requires macOS and the optional `metal` feature. The CPU path is still the default.

## Run the optimizer

Given a multi-objective optimizer, an arithmetic objective with metrics
`loss` and `complexity`, finite f32 input and target pairs and a selected
registry ID, use the normal optimizer entry point.

```rust
use irongolem::golem::optimisers::{
    metal::{MetalPipeline, RegressionData}, MultiObjectiveEvaluator,
};

let data = RegressionData::new(pairs)?;
let mut queue = MetalPipeline::new(registry_id, 1_048_576, 64, &data)?;
let mut evaluator = MultiObjectiveEvaluator::asynchronous(&objective, 256, &mut queue)?;
let front = optimizer.optimise_batched(&mut evaluator)?;
```

The [hardware check](../../benchmarks/metal_eval/apple/overlap.rs)
also shows how to bind a cache for a deterministic restart. Include the
data version, fit seed, device, groups, objective and precision in the
scope. Earlier successful restarts can supply hits. Inherited fitness
requires no device work.

- **Scheduling.** Each population starts with an empty queue. The optimizer
  submits up to two batches. While the GPU runs, the host restores the next
  graphs, checks the cache, packs instructions and copies inputs. Each
  collection frees a slot. The optimizer drains the tail before advancing
  selection or publishing scores to the cache. A time limit prevents new
  dispatches. Waiting for already submitted work can take longer.
- **Other backends.** Implement `AsyncBatchEvaluator`. A successful
  `submit` takes ownership of all data needed beyond the call. A rejected
  submission adds nothing. `collect` consumes the oldest batch even on
  failure. Its rows may be reordered and must carry the submitted IDs.
  `pending` counts uncollected batches. The optimizer drains outstanding
  submissions after an error and returns the original failure.
- **Direct use.** Import the trait, call `submit` twice, then alternate
  `collect` and `submit`. Collect the final batch too. An empty submission,
  a third outstanding batch and a collection on an empty queue fail.
  Dropping the Metal queue waits for outstanding work. The queue keeps
  no borrowed graph data. The sample dataset stays fixed for its lifetime.
- **Memory.** The total limit is split equally across two slots, each
  rounded down to whole host pages. At 1 MiB each batch may use up to
  512 KiB, including graph instructions, samples, outputs and partial
  sums. Both slots must accommodate their own copy of the input. See
  the [017 size formula](../017-metal-kernel-optimization/quickstart.md).
  Lower the graph batch size or use the existing synchronous streaming
  method for samples too large for one slot. Host data, driver allocations
  and compiled pipelines are outside this explicit buffer cap.
  `allocated_bytes()` includes retained idle buffers. Calling
  `release_idle_buffers()` leaves in-flight commands alone.

## Reproduce the hardware comparison

Build in release mode from the workspace root on a Mac with Metal access.

```sh
cargo build --locked --release -p irongolem-bench --features metal --example metal_eval
runner=target/release/examples/metal_eval
"$runner" --list
```

Set `DEVICE` to a listed registry ID. The measured device was visible
on the host and hidden inside the sandbox. Run the asynchronous check before
timing, with other workloads idle.

```sh
set -e
out=$(mktemp -d)
"$runner" --verify-async --device "$DEVICE" --memory-bytes 1048576 > "$out/verified.json"
"$runner" --benchmark-async --device "$DEVICE" --memory-bytes 1048576 > "$out/benchmark.json"
python3 benchmarks/018-async-evaluation/audit.py "$out/verified.json" "$out/benchmark.json"
```

The benchmark repeats the asynchronous checks before timing. Each GPU
arm allocates empty slots on demand and releases data buffers after the
timed interval. The first input copy and final readback are included.

## Recheck without a GPU

```sh
python3 benchmarks/018-async-evaluation/audit.py
cargo test --locked -p irongolem-tests --test unit multi_objective::batched_multi
cargo test --locked --workspace
cargo test --locked --release --workspace -- --test-threads=1
cargo test --locked --workspace --features irongolem/metal -- --test-threads=1
cargo test --locked --release --workspace --features irongolem/metal -- --test-threads=1
cargo fmt --all -- --check
cargo clippy --locked -p irongolem -p test-support -p irongolem-bench --all-targets -- -D warnings
cargo clippy --locked -p irongolem -p test-support -p irongolem-bench --features irongolem-bench/metal --all-targets -- -D warnings
RUSTDOCFLAGS="-D warnings" cargo doc --locked -p irongolem --features metal --no-deps
```

With no arguments the [audit](../../benchmarks/018-async-evaluation/audit.py) reads the saved 018 results
and compares buffer sizes with the [017 verification](../../benchmarks/017-metal-kernel-optimization/data/verified.json).
See [progress](progress.md) for the observed throughput and limits.
