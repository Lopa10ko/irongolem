# Implementation plan · Native population evolution

Use the existing `EvoGraphOptimizer`, generation keeper, reproduction
controller and operator tests. Check the rules in the
[specification](spec.md) against GOLEM 0.5.0 and first capture failing
fixtures. Keep changes in the library and unit tests. Do not change
`optimise_bounded_distinct`, the FEDOT adapter or any benchmark policy.

- Share the archive update between the ordinary and extension paths.
  Keep history and archive snapshots aligned. Force mutation only when drawing a parent
  for extension. Clone each refill graph independently. Memoize copied
  nodes before following their parents to retain shared nodes and cycles.
- Use ordered vectors for populations, with a UID index for replacement.
  Follow the reference selection and reproduction dictionaries. Check
  that thresholds and attempts are unchanged.
- Compare both results with the parents before constructing new
  individuals. Limit the elite prefix according to the incoming population.
- Add a typed choice of inheritance with a generational default. Reuse
  the existing selection operator and its random state. Test with a
  deterministic custom selection and a real optimizer history.

Run the [native example](../../crates/irongolem/examples/native_search.rs)
with two CPU workers and check its labeled history. Run focused tests against the previous library and the integrated code.
Run the seeded reproduction case in at least 20 processes, then run the
workspace, formatting, Clippy and the pinned Python reference tests.
Keep the measured Spec 012 build immutable while integrating this work.
