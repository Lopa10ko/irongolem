# Graph search and benchmark records

| Record | Fields and invariants |
| --- | --- |
| Graph catalogue | Canonical graph ID, converted graph and ordered edit families. Each destination is a different legal graph in the pinned catalogue. One contiguous index per ID provides run-local membership. |
| Individual | Submission ID, graph index, lineage and fitness or error. IDs are assigned in dispatch order. Six initial individuals have no parent or mutation. Every offspring has exactly one earlier scored parent and one legal mutation. |
| Fit record | Five reserved fold slots per individual, each with a fit and score row digest and one terminal outcome. Store whether the root invocation was confirmed, skipped or unknown. Unknown work stays distinct from a confirmed invocation. |
| Policy pin | Rust policy ID, binary digest, source and catalogue digests, scheduler settings and seeds. Each development manifest binds the same pin. Rust and GOLEM terminal records carry their actual policy IDs. |
| Frozen selection | Each dataset points to its starter choice or unavailability, twenty terminal run digests and their winners or failure outcomes, plus source, fold and policy fingerprints. The suite receipt binds both datasets. |
| Held-out records | Distinct refits per dataset and graph, row-aligned predictions and test scores. Refit and prediction records have receipt fingerprints and phase timestamps. |
| Paired comparison | Dataset and seed join the Rust and GOLEM winners to the common starter. Record confirmed work, eligibility, both test differences and descriptive ties. Four adjusted lower bounds describe the complete cohorts. |

Before dispatch, an individual reserves five slots. Dispatch produces a
scored or failed outcome. Each run reaches a terminal limit, exhaustion
or interruption. Both datasets' terminal outcomes precede selection freeze,
and refits precede test feature access. Test label access follows durable
prediction records for both datasets. See the [benchmark contract](contracts/benchmark.md).
