# Implementation plan · Metal evaluation

The main session owns Spec 016, implementation, checks and handoff. The
baseline is the working tree at `48c83b4` through 015, Rust 1.85.0 and
Specify 1.4.0. Use the existing [015 callback](../015-batched-multi-objective/quickstart.md)
and [014 arithmetic example](../../crates/irongolem/examples/multi_objective.rs).
No optimizer policy changes are needed.

1. Add an opt-in `metal` feature with a target-specific Rust binding.
   Compile numeric graph validation and a CPU reference without requiring
   GPU access. List devices via Metal and match the requested registry ID.
2. Pack each validated DAG into a single-output instruction sequence.
   Encode opcode and parent slots in one u32. Implicit x feeds primary
   unary nodes. Binary nodes use the original ordered operands. Reject
   unsupported data before encoding a command. Share this representation
   with the CPU control and check it against independent arithmetic.
3. Use one shared Metal buffer per synchronous dispatch. Include header,
   graph offsets, instructions, input/target pairs and output pairs.
   Preflight requested bytes, device alignment and capabilities, then
   check the allocated size. Synchronize before reading results. Release
   the command resources inside an autorelease pool. A threadgroup of
   256 threads per graph accumulates f32 squared errors and reduces them.
   The CPU uses the same reduction order on a bounded Rayon pool.
4. Check the original six-generation problem with seed 42, plus a
   branching graph, reordered operands, failures and the memory boundary.
   The hardware check must verify actual command completion and timestamps.
5. The benchmark uses 256 distinct fixed arithmetic graphs, a uniform
   x grid on [-1,1) and target 2x²+1. Use the agreed two warm-ups and
   ten paired rounds on Metal and CPU pools of two and eight threads.
   Rotate the order. Recopy graph data and all samples each time. Log
   wall time, packing, transfer, device command time and output handling.
   Recheck scores outside the timer. Record every observation with the
   environment and report mean and median. Keep all other checks out
   of the timed interval.

Run the [verification commands](quickstart.md) and record results in
[progress.md](progress.md). Preserve earlier benchmark artifacts.
