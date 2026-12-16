# Run Spec 017

The default build uses the CPU. The opt-in Metal implementation runs on
macOS. It accepts the [016 arithmetic operations](../016-metal-evaluation/quickstart.md)
on one-output DAGs of 1–32 nodes. Binary operands follow edge order. The
input consists of finite f32 pairs. Each result contains mean squared
error followed by node count.

## Reproduce the comparison

From the workspace root, use a terminal that can see the GPU.

```sh
cargo build --locked --release -p irongolem-bench --features metal --example metal_eval
runner=target/release/examples/metal_eval
"$runner" --list
```

Set `DEVICE` to a listed numeric registry ID. The measured Mac exposed
an empty device list inside the sandbox and a single device on the host.
An unavailable device fails explicitly. Use an otherwise idle machine.

```sh
set -e
out=$(mktemp -d)
"$runner" --verify-optimized --device "$DEVICE" --memory-bytes 1048576 > "$out/verified.json"
"$runner" --benchmark-optimized --device "$DEVICE" --memory-bytes 1048576 > "$out/benchmark.json"
python3 benchmarks/017-metal-kernel-optimization/audit.py "$out/verified.json" "$out/benchmark.json"
```

The first command using the runner verifies every kernel, including the
full workload and memory boundary. It also checks the four optimized
variants with a 64 KiB stream. The benchmark checks each result after
stopping its timer. It includes both CPU pools, original Metal and all
four variants. The original `--verify` and `--benchmark` modes still
run the 016 protocol. To audit the [saved measurements](../../benchmarks/017-metal-kernel-optimization/data/apple-m3-pro.json)
on any host, run the script with no arguments.

## Choose how much data to retain

The [Rust example](../../benchmarks/metal_eval/apple.rs)
shows both single-dispatch and streaming calls. With an existing
multi-objective optimizer and a slice of input pairs, the streaming
callback looks like this.

```rust
use irongolem::golem::optimisers::{
    metal::MetalEvaluator, MultiObjectiveEvaluator,
};

let mut gpu = MetalEvaluator::optimized(registry_id, 1_048_576, 64)?;
let mut evaluator = MultiObjectiveEvaluator::external(&objective, 256, |batch| {
    gpu.evaluate_streaming(pairs.chunks(65_537), batch)
})?;
let front = optimizer.optimise_batched(&mut evaluator)?;
```

- The last constructor argument selects 1, 4, 16 or 64 threadgroups per
  graph. Use `MetalEvaluator::new(registry_id, limit)` for the original
  kernel. Use `evaluate(&data, batch)` if one dispatch must fit.
- For G graphs, N total nodes and S sample pairs, reserve
  `4 × (3 + 3G + N + 2S)` bytes plus `4 × G × groups` bytes for partial
  sums when using multiple groups. The evaluator rounds the limit down
  to whole host pages and checks the actual allocation. It retains one
  data buffer per optimized evaluator. Driver, pipeline and host memory
  lie outside that limit. A larger call releases the old buffer before
  allocating its replacement.
- Streaming accepts an iterator of borrowed slices and splits them to
  fit. Each piece must accommodate all graphs and at least one pair.
  Reduce the graph batch size if that fails. The GPU returns a mean per
  graph for each piece. Rust combines these in f64 weighted by the
  sample count. A non-finite graph loss fails its row. Empty input or
  a malformed sample aborts the call without publishing partial scores.
  `last_dispatch()` reports peak buffer allocation and cumulative copies
  and times for a successful nonempty call.
- For deterministic restarts, `MultiObjectiveCache::bounded(scope,
  &objective, limit)` keeps the first successful distinct graphs up to
  an entry count. Zero disables retention. The original constructor is
  unbounded. Include the data, objective, seed, device, precision, kernel,
  group count and sample partition in the scope. A different reduction
  order can shift f32 results. Bind it with the [015 restart API](../015-batched-multi-objective/quickstart.md).

## Check the workspace

```sh
cargo test --locked --workspace
cargo test --locked --release --workspace -- --test-threads=1
cargo test --locked --workspace --features irongolem/metal -- --test-threads=1
cargo test --locked --release --workspace --features irongolem/metal -- --test-threads=1
cargo fmt --all -- --check
cargo clippy --locked -p irongolem -p test-support -p irongolem-bench --all-targets -- -D warnings
cargo clippy --locked -p irongolem -p test-support -p irongolem-bench --features irongolem-bench/metal --all-targets -- -D warnings
RUSTDOCFLAGS="-D warnings" cargo doc --locked -p irongolem --features metal --no-deps
python3 benchmarks/017-metal-kernel-optimization/audit.py
```

These checks can run without a visible GPU. The two runner commands
above exercise the hardware. See the [verification record](progress.md)
for the results and limits of this comparison.
