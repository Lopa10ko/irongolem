# Run the Metal evaluator

Use the workspace Rust toolchain on macOS with a visible Metal device.
The default build keeps the CPU path. The optional `metal` feature
enables the [arithmetic evaluator](../../crates/irongolem/src/golem/optimisers/evaluation/metal/mod.rs)
and the macOS [device implementation](../../crates/irongolem/src/golem/optimisers/evaluation/metal/runtime.rs).

```sh
cargo build --locked --release -p irongolem --features metal --example metal_eval
runner=target/release/examples/metal_eval
"$runner" --list
```

Set `DEVICE` to the numeric `registry_id` from the list on your host.
An empty list means the process cannot see a GPU. On the measured Mac
the sandbox hid the GPU, so the hardware checks ran with host access.
The runner never chooses another device automatically.

```sh
set -e
out=$(mktemp -d)
"$runner" --verify --device "$DEVICE" --memory-bytes 1048576 > "$out/verified.json"
"$runner" --benchmark --device "$DEVICE" --memory-bytes 1048576 > "$out/benchmark.json"
```

Verification checks the ordered branches of a DAG, a mixed batch with
one overflow, an unknown device, the six-generation optimization,
a cached restart and the memory boundary on the full workload. The
benchmark repeats the small parity checks, then runs the full paired
workload. An invalid score in a measured row aborts the comparison.

## Use the backend in Rust

The [live replay](../../crates/irongolem/examples/metal_eval/apple.rs)
shows both callbacks. Given an objective with quality metric `loss` and
complexity metric `complexity`, the device call takes this form.

```rust
use irongolem::golem::optimisers::{
    metal::{MetalEvaluator, RegressionData}, MultiObjectiveEvaluator,
};

let data = RegressionData::new(vec![[-1., 3.], [0., 1.], [1., 3.]])?;
let mut gpu = MetalEvaluator::new(registry_id, 1_048_576)?;
let mut evaluator = MultiObjectiveEvaluator::external(&objective, 256, |batch| {
    gpu.evaluate(&data, batch)
})?;
let front = optimizer.optimise_batched(&mut evaluator)?;
```

The scorer accepts finite `[input, target]` pairs in f32. It evaluates
mean squared error and node count. A DAG must have one output and at
most 32 nodes. Each primary unary operation reads the sample input.
An internal unary operation takes one parent. Binary operations take
two parents in edge order. Shared ancestors are computed once per sample.

| Arity | Operations |
| --- | --- |
| Unary | `identity`, `square`, `double`, `increment`, `half`, `negate` |
| Binary | `add`, `subtract`, `multiply` |

Unknown operations, node parameters and malformed graphs are rejected.
The backend runs the [Metal kernel](../../crates/irongolem/src/golem/optimisers/evaluation/metal/regression.metal).
It cannot execute arbitrary Rust callbacks or fit FEDOT models.

## Choose the memory budget

For G graphs, N total nodes and S samples, the shared data buffer needs
`4 × (3 + 3G + N + 2S)` bytes before padding. This includes the header,
offsets, instructions, all samples and two scores per graph. Request IDs
remain on the host. The evaluator rounds the usable ceiling down to a
whole number of host memory pages, checks the device limit and allocation
estimate, then checks the actual allocation before dispatch. A rejected
batch returns an error. Reduce the graph batch size or raise the limit
if the workload does not fit.

The ceiling applies to the evaluator's single live Metal data buffer.
It excludes host-side collections, driver and pipeline memory, and
on-chip execution resources. Each call waits for completion before
reading the shared buffer. `last_dispatch()` returns timing and byte
counts for a successful nonempty call. Include the dataset, operations,
device and precision when constructing an optional 015 cache scope.

## Check the workspace

```sh
cargo test --locked --workspace -- --test-threads=1
cargo test --locked --workspace --features irongolem/metal -- --test-threads=1
cargo test --locked --release --workspace --features irongolem/metal -- --test-threads=1
cargo fmt --all -- --check
cargo clippy --locked -p irongolem -p test-support -p irongolem-bench --features irongolem/metal --all-targets -- -D warnings
RUSTDOCFLAGS="-D warnings" cargo doc --locked -p irongolem --features metal --no-deps
```

These commands check the portable logic and build. Use `--verify` to
exercise the actual hardware. The [verification record](progress.md)
links the measured data and the final memory check.
