# Tasks · 022

The main session owns these tasks in order. Each depends on the preceding
task. Follow the [plan](plan.md) and [reproduction guide](quickstart.md).

- [x] T001 [FR1] Pin 021 and run the isolated allocation diagnostic in this directory against the archived case.
- [x] T002 [FR2] Test buffer reuse and reset in the DAG and mutation modules. Integrate with single-change mutation.
- [x] T003 [FR1, FR3] Optimize measured retained storage. Exercise edits and history, rerun the diagnostic and check allocation lifetimes.
- [x] T004 [FR4] Run regressions, CPU replay, and 24 live preflight jobs with matching histories.
- [x] T005 [FR5] Run the paired matrix with run.py. Check every observation with audit.py.
- [x] T006 [FR4–5] Verify the saved benchmark, all source hashes, rebuild, formatting, Clippy, Rustdoc and diff. Report gains and limits.

[Verification record](progress.md) · [Paired results](../../benchmarks/022-allocation-reuse/data/summary.csv)
