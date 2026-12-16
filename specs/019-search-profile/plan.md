# Plan · 019

The main session owns [the comparison](spec.md), implementation and review
on the local tree through 018 at `48c83b4` (Specify 1.4.0, Rust 1.85).
Keep the existing Rust optimizer and both Metal shaders unchanged in behavior.
The hypothesis is that long graphs and enough uncached work can offset
device overhead. A slower or tied complete search fails the benefit test.

1. Add opt-in phase timers to the existing evaluation, reproduction,
   inheritance, archive and history calls, compiled out in the default build.
   Split backend calls from other evaluation work. Time initialization and
   report the unclassified remainder. Never add nested or concurrent times.
2. Build branching graphs with one shared input, two arms, an ordered merge
   and a tail. Vary length across 6–8 and 16–18. Use identity, increment
   and negate for unary operations and add/subtract for binary operations.
   Constrain single changes to the same arity. Cycle x through -2 to 2 with
   target 2x²+1. Inputs and operations stay integral and the maximum sum of
   squared errors fits the exact f32 integer range. Check exact parity.
3. Use a new process per arm, seed and setting. Initialize the requested
   backend, then prime the same cache with zero, three or six generations
   on the same seed. Time a new six-generation restart, including initial
   graph creation through final choices. Measure process high-water RSS
   before and after the search, heap in use before and after releasing
   the optimizer and cache, and active buffer bytes. Record setup and
   priming separately. Use the existing 128-request batch limit for this run.
4. Save stable digests of the ordered population, scores, parent links and
   archives excluding random UIDs. Verify work and quality across all
   modes and seeds before interpreting results. Run a small preflight on
   the actual hardware. Warm up on seed 0, measure seeds 1–5, and rotate
   CPU 2, CPU 8, synchronous Metal and asynchronous Metal by seed and cell.
5. Audit all 432 runs in an independent reader. Publish raw observations,
   a results table and recommendations. Follow the [quickstart](quickstart.md)
   and record the integrated [verification](progress.md).
