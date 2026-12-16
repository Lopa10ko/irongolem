# Tasks · Batched multi-objective evaluation

All implementation paths below are relative to the library's
`golem/optimisers` module unless stated otherwise. The focused command is
`cargo test --locked -p irongolem-tests --test unit batched_multi`.

- [x] T001 [FR7] Run the existing workspace and replay 014 against the clean GOLEM pin. Compare the JSON byte for byte before code changes.
- [x] T002 [US1] [FR1, FR2, FR5] After T001 add failing tests to `irongolem-tests/tests/unit/optimizers/multi_objective/batched_multi.rs`. Integrate a reusable CPU evaluator via `evaluation`, `genetic/gp_optimizer.rs`, `genetic/operators/reproduction.rs` and `golem/api/mod.rs`. Check one and two workers against the full 014 trace.
- [x] T003 [US3] [FR3, FR6] After T002 implement external callbacks, checked reply alignment and packed inputs and outputs in `evaluation/batch.rs`, `evaluation/device.rs` and `genetic/cache.rs`. Exercise reversed rows, shared parents, parameters, partial batches and fatal errors during reproduction with the focused command.
- [x] T004 [US2] [FR4, FR5] After T003 share storage in `genetic/cache.rs` and integrate vector reuse. Test mixed and warm hits, scope and metric changes, restart ordering, failed rows and malformed batches. Recheck the 012 bounded search tests.
- [x] T005 [US1] [FR7] Add the batched replay to `crates/irongolem/examples/multi_objective.rs`. Compare the front to 014, rerun debug and release workspace checks, earlier regressions, formatting and Clippy. Record the commands, evidence and limits in this spec directory and update the roadmap.
