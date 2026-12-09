# Data model

Terms follow the [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md).

| Entity | Data and invariants |
| --- | --- |
| Graph | Reuse `ConvertedGraph` with an ordered node table and a list of parent-to-child index pairs. A node stores its operation name and parameters. When two edges use the same parent index they point to the same node. Multiple roots are allowed. Validate endpoints and graph rules before importing a graph into private linked nodes. |
| Individual | A run-local ID, a graph, its parent ID if it came from mutation, and its evaluation state. IDs increase in submission order and are independent of node UIDs and descriptive IDs. |
| Evaluation request | One ID and its graph data. A batch borrows those values for one callback. The graph data has no references into the optimizer's mutable graph. |
| Evaluation result | ID and either a finite single-objective fitness or a failure reason. A valid submission receives a single outcome after the dispatcher reconciles the complete batch. |
| Generation | Initial scored population or the result of one evolutionary step. An evolutionary step counts when it begins attempting offspring. Initial evaluation and recording the final choice consume zero evolution steps. |
| History | Ordered observations with scores and parent IDs, the limited population retained at each step, the best individual and its graph, the counters, and the stopping reason. The history must distinguish rejected graphs from evaluation failures. |

An unscored, valid individual consumes one evaluation attempt when dispatched.
It then becomes successfully evaluated or failed. A failed individual cannot
be selected. An unchanged, successfully evaluated individual carried into a
later generation retains its score and increments the reuse counter in that
generation. A mutation creates a new individual that needs its own evaluation.

The evaluation counts obey
`attempted == successful + failed`. Invalid graphs rejected before dispatch,
unknown result IDs and reused scores are counted or reported separately.
Retain the best successful observation before any population truncation.
