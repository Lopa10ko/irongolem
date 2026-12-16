# Implementation plan · Spec 018

The main session owns [the contract](spec.md), implementation and live checks.
Use the local working tree through 017 on `48c83b4`, Rust 1.85, Specify 1.4.0
and the existing optional Metal dependency. Keep Python GOLEM read-only.

1. Add a two-deep FIFO interface to the existing multi-objective evaluator.
   Move request and individual vectors between preparation and collection.
   Share ID validation, metric checks and staged cache admission with 015.
   Feed this through EvoGraphOptimizer::optimise_batched so every population
   is a synchronization point. Test a queue with reversed replies, cold and
   warm restarts and deliberate faults in the normal Rust unit suite.
2. Share allocation, encoding, wait and readback with the 017 implementation.
   The asynchronous Metal backend owns a command queue and two buffer slots
   with equal, page-rounded shares of one ceiling. Retain each submitted
   command, IDs and buffer together through completion. Keep input data borrowed
   and immutable. Dropping the backend waits for remaining commands.
3. Exercise the real GPU through the example with all group counts. Verify
   the same 42 requests and eight history snapshots as 017 and check queue
   boundaries and allocation failures before timing.
4. Reuse 017 fixtures and synchronous controls. Intersect host preparation
   intervals with Metal command execution intervals using host uptime. Check
   timestamp bounds before interpreting overlap. Use the same external timer
   for all ten arms, including the final collection. Record and independently
   audit raw rounds. Keep the 017 runner and shader available.
5. Check earlier work, archive provenance and results, and update the
   [quickstart](quickstart.md) and [handoff](progress.md).
