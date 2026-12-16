# Plan · 020

Use the main session, Rust 1.85 and Specify 1.4.0. Preserve the local
working tree through 019 at base `48c83b4`. Check the 019 source and
artifact hashes before building. Keep each release executable and record
the cumulative source changes. The [specification](spec.md) fixes scope.

1. Test against a direct oracle using the original root rule. Cover
   parameter rendering, repeated UID paths, mutable parent links and
   ambiguous text. Include live GOLEM comparison tests and Rust seeded
   replay. Use the existing port as authority for the documented differences.
2. Identify output nodes from current links. Intern exact node labels
   and sorted parent class IDs in one table per comparison. Use iterative
   traversal with a pointer memo for shared ancestors. Fall back to the
   019 text rule when legacy strings could be ambiguous or cycle markers
   depend on the visited path. Keep description APIs unchanged.
3. For mutation, avoid redundant parent copies and expensive whole-graph
   comparisons where the single-output path proves inequality. Compare
   the actual verified candidate. For crossover, reuse the comparison
   shortcut, retain inclusive probability and random draw order, and
   preserve skipped pairs without cloning them.
4. Save binaries after each step. Run 019 preflight on each and rotate
   build order within each backend, seed and setting. Use the 019 reader
   on each split of the observations. Independently match results and
   compute adjacent and overall time and memory comparisons.
5. Check the integrated workspace, earlier milestones and provenance.
   Document reproduction in [quickstart](quickstart.md) and findings
   in [progress](progress.md).
