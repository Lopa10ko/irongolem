# irongolem

`irongolem` is a Rust implementation of [GOLEM](https://github.com/aimclub/GOLEM)
for evolutionary graph optimization. You provide an objective that scores a
graph. The optimizer can search for one best graph or a Pareto front across
multiple objectives.

## Build a graph

Use Rust 1.85 or later. Add the library to your project with
`cargo add irongolem@0.2.1`.

In GOLEM, the output node is the root. This example builds a graph where
`scale` feeds into `model`.

```rust
use irongolem::{Graph, GraphDelegate, LinkedGraphNode};

fn main() {
    let scale = LinkedGraphNode::from_name("scale");
    let model = LinkedGraphNode::with_parents("model", vec![scale]);
    let graph = GraphDelegate::new(model);

    assert_eq!(graph.length(), 2);
    assert_eq!(graph.get_edges().len(), 1);
}
```

## Run a search

The [native search example](https://github.com/Lopa10ko/irongolem/blob/main/crates/irongolem/examples/native_search.rs)
evolves a two-node graph for three generations.

For batched fitness evaluation, use `MultiObjectiveEvaluator::cpu` with
a worker count and batch size. To supply your own evaluator, use
`MultiObjectiveEvaluator::external` for a callback or
`MultiObjectiveEvaluator::asynchronous` for a queue.
The [batch evaluation guide](https://github.com/Lopa10ko/irongolem/blob/main/specs/015-batched-multi-objective/quickstart.md)
covers request IDs, caching and failure handling.

Licensed under BSD-3-Clause.
