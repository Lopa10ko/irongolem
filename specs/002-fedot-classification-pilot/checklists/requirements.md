# Specification quality checklist

**Created** 2026-12-07  
**Feature** [FEDOT classification pilot](../spec.md)

- [x] The full FEDOT and GOLEM revisions and the single workload are explicit.
- [x] Rust evolution and FEDOT evaluation have observable responsibilities.
- [x] The primary scenario uses real fitting, produces an offspring and returns a test score.
- [x] The dataset splits, metric direction, limits and ties are reproducible.
- [x] Graph conversion and score agreement have acceptance checks.
- [x] Rejection, failed evaluation and interrupted runs have defined outcomes.
- [x] The timing comparison controls workload and resources and records actual work.
- [x] Every requirement has named acceptance evidence. The transport and evaluator integration design belong in planning.

This review covers the specification. Runtime acceptance evidence comes from
implementation and the pilot runs.
