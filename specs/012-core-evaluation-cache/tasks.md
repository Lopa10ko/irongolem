# Tasks · Rust evaluation cache

- [x] T001 [FR1–3] Specify failing native cases in `irongolem-tests/tests/unit/optimizers/bounded_search.rs`. Check five seeded searches, batch identity, failure recovery, provenance, scope, topology and worker limits.
- [x] T002 [FR1–3] After T001 implement the cache and CPU dispatcher in `crates/irongolem/src/golem`. Run the bounded search tests with the original APIs and the opt-in evaluator.
- [x] T003 [FR5] Independently replay both pin sets with `test_cross_restart_data.py --source-dir`. Register pins in `benchmarks/fedot_pilot/cv_data.py` and test active and mismatched policies.
- [x] T004 [FR2, FR4] After T002 integrate the pilot in `benchmarks/fedot_pilot/{main,timed,evaluation_cache}.rs`. Test hit fidelity, provenance, cutoff, the workspace and strict Clippy.
- [x] T005 [FR4–5] After T003–4 stage the sealed suite, verify both live cutoff fixtures and all starter folds, then run the paired searches, audit, freeze and confirm per the quickstart.
- [x] T006 [FR1–5] Replay the journals independently and record coverage, work, reserve comparisons, limitations and the next Rust capability in `progress.md` and the program scope.
