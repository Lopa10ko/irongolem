# Tasks · Multi-objective search

The [quickstart](quickstart.md) contains the acceptance commands. The
reference reviewer owned T001. The main session verified T001 and owned
T002–T006. The [verification record](progress.md) covers the integrated tree.

- [x] T001 [FR1–FR4] Replay the pinned Python implementation in `benchmarks/014-native-multi-objective/reference.py`. Compare the fixture against a clean checkout and confirm both counterexamples.
- [x] T002 [FR1–FR2] Test metric positions, failures, dimensions, weighting and dominance. Implement in `optimisers/{objective,fitness}.rs`.
- [x] T003 [FR3] After T002 implement ordered Pareto updates and improvement tracking in `archive.rs` and `genetic/parameters/generation_keeper.rs`. Check each snapshot, ties and capacity.
- [x] T004 [FR4] After T002 implement and verify survivor selection in `genetic/operators/selection.rs` and `genetic/params.rs` against the pinned cases and independent density and crowding examples.
- [x] T005 [FR4–FR5] After T003 and T004 integrate the operators in `genetic/gp_optimizer.rs`, `evaluation.rs` and `api/mod.rs`. Check both entry points, inheritance, failures, history and a runnable native example.
- [x] T006 [FR6] Run the integrated workspace, release cases, formatting, Clippy, Python reference cases and prior regression checks. Update the roadmap and `progress.md` with evidence and limitations.
