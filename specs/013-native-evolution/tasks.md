# Tasks · Native evolution

The orchestrator owns the changes in the paths below. The reference
reviewer supplied source and fixture locations.

- [x] T001 [US1] Test the generation budget, extension, archive, stagnation and graph independence. Repair `gp_optimizer.rs`, `populational_optimizer.rs`, `generation_keeper.rs`, `mutation.rs`, `structure.rs` and the clone helper in `dag/linked_graph.rs`.
- [x] T002 [US2] Test order and recovery in selection and reproduction and match the default maximum depth in `params.rs`. Repair `operators/{selection,reproduction}.rs`. Repeat the minimum-ratio test in separate processes.
- [x] T003 [US3] Test unchanged offspring and large archives. Repair `operators/{crossover,elitism}.rs`.
- [x] T004 [US4] After T002 implement inheritance in `genetic/operators` and the optimizer. Test direct and steady-state survivor membership and invocation before elitism.
- [x] T005 [US1–4] After T001–4 verify the pinned GOLEM cases, the native example, release and workspace tests, formatting and strict Clippy. Record the preceding failures, tests, limitations and next work.
