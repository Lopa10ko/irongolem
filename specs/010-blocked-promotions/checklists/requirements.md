# Specification quality checklist for blocked promotions

- **Created** 2026-12-10
- **Feature** [Specification](../spec.md)

## Content quality

- [x] The motivation traces to the archived top-ten CV audit.
- [x] Each scenario states an observable selection, timing or access outcome.
- [x] The required scenarios, requirements, entities, success criteria and assumptions are present.

## Requirement completeness

- [x] The 0.010 margin, exact boundary and one-slot rule are testable with stored scores.
- [x] Short pools, an existing below-margin finalist and empty replacement pools have explicit outcomes.
- [x] Both selectors share five timed searches, one ordered shortlist, one confirmation ledger and up to four fit attempts.
- [x] Ties, failed or late results, timing violations and shared fallbacks have defined outcomes.
- [x] Fresh group-aware assignments require class coverage and keep linked groups together.
- [x] Reserve access follows the joint shortlist receipt. Both holdouts stay sealed from staging through completion.
- [x] The report defines a blocked promotion, includes all scheduled trials and specifies the scored sample and conditional denominators.

## Feature readiness

- [x] Each functional requirement maps to observable acceptance evidence.
- [x] The scenarios cover substitution, shared selection and the frozen stop condition.
- [x] The specification identifies dataset and workload choices for planning.
- [x] Code structure and storage details belong in the plan.
