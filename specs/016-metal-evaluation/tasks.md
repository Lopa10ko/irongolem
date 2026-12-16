# Tasks · Metal evaluation

Implementation paths are relative to `crates/irongolem` unless specified.
The main session owns all tasks. Follow [the plan](plan.md) and
[acceptance commands](quickstart.md).

- [x] T001 [US1] [FR1, FR7] Verify the 015 workspace, Metal discovery and device identity. Add the target-specific dependency in Cargo.toml.
- [x] T002 [US2] [FR2, FR3] After T001 write failing tests and implement arithmetic graph encoding, memory checks and CPU scoring in src/golem/optimisers/evaluation/metal. Check malformed graphs, topology, individual failures and sizes.
- [x] T003 [US1] [FR1, FR2, FR4] After T002 implement the Rust Metal dispatcher and shader in the same module. Validate selected device, allocation and command status. Verify a real execution and both rejection paths.
- [x] T004 [US2] [FR4, FR5] After T003 add the hardware replay under `benchmarks/metal_eval/`. Check scores, populations and archives through 015, including a cached restart.
- [x] T005 [US3] [FR6] After T004 run the fixed 256 × 16,384 comparison. Save per-round measurements and mean and median throughput, including transfers.
- [x] T006 [FR7] Run the integrated CPU and feature builds, previous regressions, formatting, Clippy and Rustdoc. Update the roadmap and verification record.
