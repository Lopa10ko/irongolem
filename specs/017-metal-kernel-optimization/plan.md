# Implementation plan · Spec 017

The base is the local working tree through 016 on `48c83b4`, Rust 1.85
and Specify 1.4.0. The main session owns the implementation and checks.
The [specification](spec.md) fixes the experiment and acceptance criteria.

1. Bound temporary storage in the existing population dispatcher. Fill
   one miss batch at a time, preserving order across hits. Stage only
   first successful keys that fit the optional entry limit. Commit after
   all chunks pass. Borrow history and traverse lineage iteratively for
   serialization. Test mixed and malformed replies and large histories.
2. Keep the 016 general packer for the CPU and original Metal control.
   Compile the optimized path directly from indexed graphs to two flat
   arrays with bounded per-graph scratch. Reject bad edges and repeated
   parents. Acyclic graphs with exactly one output are connected.
   Cross-check instructions against the 016 path.
3. Give each optimized thread four sample values and interpret each
   instruction once for those values. Use 64 threads per group. Distribute
   256-sample blocks among groups and mask the last partial block.
   For multiple groups, store one f32 partial per group per graph.
   Use a second compute encoder in the same command buffer to reduce them.
4. Reuse a single capped Metal buffer per optimized evaluator. Include
   partial sums in checked size arithmetic before allocation. Add a
   streaming call that borrows sample slices, subdivides them to fit,
   and combines losses weighted by sample count. Check tails, overflows,
   buffer growth and the failure path.
5. Keep the 016 runner available. Verify the optimized paths on hardware
   before timing, then run all seven arms with the approved work, controls
   and repeat count. Store raw observations, provenance and an independent
   reconciliation. The [quickstart](quickstart.md) documents reproduction
   and [progress](progress.md) records the integrated revision and limits.
