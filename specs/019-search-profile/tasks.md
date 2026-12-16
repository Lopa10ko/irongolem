# Tasks · 019

The main session owns the [plan](plan.md), [verification](quickstart.md) and [results](progress.md).

- [x] T001 [FR1, FR4] Test the optional timers in the optimizer crate. Keep the 018 control paths and default behavior intact.
- [x] T002 [FR1–4] After T001 build the Rust example and isolated runner. Check branching graphs, valid mutations, actual cache priming, memory boundaries and ordered parity.
- [x] T003 [FR3–5] After T002 pass live parity, then run all 18 cells and four arms with the fixed seed schedule. Preserve raw runs and provenance.
- [x] T004 [FR4–5] After T003 independently reconcile work, digests, phase totals, memory, means, medians and paired wins. Rank likely improvements with limitations.
- [x] T005 [FR6] Check earlier work, documentation, formatting, strict Clippy, Rustdoc and the final diff. Reconcile all requirements.
