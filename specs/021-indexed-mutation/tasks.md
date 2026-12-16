# Tasks · 021

The main session owns all tasks in order. Each task depends on its predecessor.
Use the [plan](plan.md) and [reproduction guide](quickstart.md).

- [x] T001 [FR1, FR4] Check GOLEM, the 020 source hashes, audit and release binary. Run the existing mutation tests.
- [x] T002 [FR1–2] Add a differential oracle and retry tests in the Rust mutation tests. Run them on 020 first.
- [x] T003 [FR1–3] Implement private indexed storage under the DAG module and integrate the genetic mutation operator. Check optimized and fallback routes, custom verifiers and seeded parity.
- [x] T004 [FR4] Run workspace regressions, CPU replay and live Metal preflight. Compare both builds to archived 020 search histories.
- [x] T005 [FR4–5] Run the interleaved matrix with run.py. Check every record with audit.py and preserve raw measurements and hashes.
- [x] T006 [FR5] Rebuild the control in a temporary copy. Check documentation, result tables, formatting, Clippy, Rustdoc and diff. Record time, memory and limitations.

[Verification record](progress.md) · [Results](../../benchmarks/021-indexed-mutation/data/summary.csv)
