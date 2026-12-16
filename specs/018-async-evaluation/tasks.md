# Tasks · Spec 018

The main session owns these tasks. Paths are relative to the existing
optimizer module, test package and Metal example. See the [quickstart](quickstart.md) and [verification record](progress.md).

- [x] T001 [US1, FR1–2] Capture the 017 baseline. Add failing FIFO, rollback and restart tests in multi_objective/batched_multi.rs and implement the evaluator in evaluation/batch.rs. Check the 014 generation and archive.
- [x] T002 [US2, FR1, FR3] After T001 implement retained commands and two bounded slots in evaluation/metal/runtime.rs. Check command lifetime, transfers and simultaneous memory usage.
- [x] T003 [US1–2, FR2–4] After T002 add hardware replay in metal_eval/apple. Check all variants on the reference search, changed graphs, tails, failure, full and empty queues, and budgets.
- [x] T004 [US3, FR5] After T003 passes on hardware, run the matched comparison, independently audit timing, work, errors and memory, then record results in `benchmarks/018-async-evaluation/data/`.
- [x] T005 [FR6] Check earlier specs and final diff, update the README, roadmap and progress, and reconcile [requirements](spec.md).
