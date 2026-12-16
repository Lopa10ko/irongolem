# Tasks · 020

The main session owns [implementation](plan.md) and [verification](quickstart.md).

- [x] T001 [FR1, FR4] Check and build the unchanged 019 control, inspect GOLEM and establish a differential oracle in the DAG tests.
- [x] T002 [FR1–2] After T001 implement comparison in the DAG module. Verify edge cases, sharing, depth and live edits. Build the equality variant.
- [x] T003 [FR3] After T002 optimize mutation, test no-ops, verifier edits and provenance, and build the mutation variant.
- [x] T004 [FR3] After T003 optimize crossover. Verify equal parents, skipped pairs, mixed operators, retries and RNG state. Build the final variant.
- [x] T005 [FR4–5] After T004 verify all builds on hardware, run the matched suite and independently audit all measurements.
- [x] T006 [FR5] Check regressions, docs, hashes, formatting, Clippy, Rustdoc and final diff. Record limitations and next recommendation.

[Results and verification evidence](progress.md) · [Per-setting results](../../benchmarks/020-graph-equality/data/summary.csv)
