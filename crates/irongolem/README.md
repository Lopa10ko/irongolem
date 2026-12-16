# irongolem

`irongolem` is a Rust implementation of [GOLEM](https://github.com/aimclub/GOLEM)
for evolutionary graph optimization. You provide an objective that scores a
graph. The optimizer can search for one best graph or a Pareto front across
multiple objectives.

## Build a graph

Use Rust 1.85 or later. Add the library to your project with
`cargo add irongolem@0.2.0`.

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

The [single-objective example](https://github.com/Lopa10ko/irongolem/blob/main/crates/irongolem/examples/native_search.rs)
evolves a two-node graph for three generations. The
[multi-objective example](https://github.com/Lopa10ko/irongolem/blob/main/crates/irongolem/examples/multi_objective.rs)
trades prediction error against graph size. Both examples ship with the crate.

CPU evaluation is the default. The optional `metal` feature enables the
macOS Metal backend for arithmetic graphs. The `search-profile` feature
adds search timers and enables `metal`. The `metal_eval` and `search_profile`
runners live in the [repository benchmark package](https://github.com/Lopa10ko/irongolem/tree/main/benchmarks).

Licensed under BSD-3-Clause.
