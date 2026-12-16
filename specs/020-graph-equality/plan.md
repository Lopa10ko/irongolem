# Plan · 020

1. Test against a direct oracle using the original root rule. Cover
   parameter rendering, repeated UID paths, mutable parent links and
   ambiguous text. Include live GOLEM comparison tests and Rust seeded
   replay. Use the existing port as authority for the documented differences.
2. Identify output nodes from current links. Intern exact node labels
   and sorted parent class IDs in one table per comparison. Use iterative
   traversal with a pointer memo for shared ancestors. Fall back to the
   original text rule when legacy strings could be ambiguous or cycle markers
   depend on the visited path. Keep description APIs unchanged.
3. For mutation, avoid redundant parent copies and expensive whole-graph
   comparisons where the single-output path proves inequality. Compare
   the actual verified candidate. For crossover, reuse the comparison
   shortcut, retain inclusive probability and random draw order, and
   preserve skipped pairs without cloning them.
