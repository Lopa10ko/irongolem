# Tasks · GPU and memory optimization

Paths refer to the irongolem library's `golem/optimisers` module unless
otherwise specified. The main session owns each task. Use the
[verification commands](quickstart.md) and [integrated results](progress.md).

- [x] T001 [FR1] Verify the existing Metal workspace, pinned shader and CPU workload before edits.
- [x] T002 [US2] [FR4] After T001 test bounded batches and cache admission in `evaluation/batch.rs` and `genetic/cache.rs`. Check history serialization and leaderboard behavior in `opt_history.rs`.
- [x] T003 [US1] [FR1, FR2, FR4] After T001 compare direct compilation with the old packer and test sizing in `evaluation/metal`. Keep the original shader and controls unchanged.
- [x] T004 [US1] [FR2, FR3] After T003 implement vectorized evaluation, partial sums, reduction and buffer reuse in `evaluation/metal`. Check the memory ceiling and streamed results on the actual device.
- [x] T005 [US3] [FR2, FR5] After T002 and T004 extend `crates/irongolem/examples/metal_eval`. Verify every variant before timing, retain the two CPU controls, and independently audit all measurements.
- [x] T006 [FR6] Check earlier milestones, debug and release builds, formatting, Clippy, Rustdoc and the final diff. Record evidence and update the roadmap.
