//! Translate only the evaluator's copy of each submitted expression.
use irongolem::golem::dag::{ConvertedGraph, Graph, GraphDelegate};
use irongolem::golem::optimisers::{default_graph_verifier, MultiObjectiveBatch};
use serde_json::{json, Value};
use std::cell::RefCell;
use std::hash::{DefaultHasher, Hash, Hasher};

pub fn admissible(graph: &GraphDelegate) -> bool {
    if !(1..=32).contains(&graph.length()) || graph.root_nodes().len() != 1 {
        return false;
    }
    for node in graph.nodes() {
        let node = node.read().unwrap();
        match node.nodes_from.as_slice() {
            [] | [_] => (),
            [a, b] if !std::sync::Arc::ptr_eq(a, b) => (),
            _ => return false,
        }
    }
    default_graph_verifier()(graph) && (1..=18).contains(&graph.depth())
}

fn adapt(graph: &mut ConvertedGraph) -> Result<usize, String> {
    let n = graph.nodes.len();
    if !(1..=32).contains(&n) {
        return Err("Expression length outside device limits".into());
    }
    let mut arity = [0u8; 32];
    for &(parent, child) in &graph.edges {
        if parent >= n || child >= n || arity[child] == 2 {
            return Err("Invalid expression edge".into());
        }
        arity[child] += 1;
    }
    let mut changes = 0;
    for (node, inputs) in graph.nodes.iter_mut().zip(arity) {
        let op = match (node.name.as_str(), inputs) {
            ("identity" | "increment", 2) => "add",
            ("negate", 2) => "subtract",
            ("add", 0 | 1) => "identity",
            ("subtract", 0 | 1) => "negate",
            ("identity" | "increment" | "negate" | "add" | "subtract", _) => continue,
            _ => return Err("Unknown arithmetic operation".into()),
        };
        node.name = op.to_owned();
        changes += 1;
    }
    Ok(changes)
}

#[derive(Default)]
struct Requests {
    original: DefaultHasher,
    scoring: DefaultHasher,
    submitted: usize,
    adapted: usize,
    changed_nodes: usize,
}

thread_local! {
    static TRACE: RefCell<Requests> = RefCell::default();
}

pub fn dispatch<T>(
    batch: MultiObjectiveBatch<'_>,
    evaluate: impl FnOnce(MultiObjectiveBatch<'_>) -> Result<T, String>,
) -> Result<T, String> {
    let mut copies = batch.requests.to_vec();
    TRACE.with_borrow_mut(|t| -> Result<(), String> {
        for row in &mut copies {
            if row.id != t.submitted {
                return Err("Out-of-order request".into());
            }
            row.id.hash(&mut t.original);
            row.graph.hash(&mut t.original);
            let changed = adapt(&mut row.graph)?;
            row.id.hash(&mut t.scoring);
            row.graph.hash(&mut t.scoring);
            t.submitted += 1;
            t.adapted += usize::from(changed != 0);
            t.changed_nodes += changed;
        }
        Ok(())
    })?;
    evaluate(MultiObjectiveBatch {
        requests: &copies,
        ..batch
    })
}

pub fn take() -> Value {
    let t = TRACE.take();
    json!({
        "raw":format!("{:016x}",t.original.finish()),
        "scored":format!("{:016x}",t.scoring.finish()),
        "submitted":t.submitted,"adapted":t.adapted,"changed_nodes":t.changed_nodes
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use irongolem::golem::dag::ConvertedNode;
    use irongolem::golem::optimisers::EvaluationRequest;

    #[test]
    fn caller_and_edge_order_survive_adaptation_and_dispatch_failure() {
        let graph = ConvertedGraph {
            nodes: ["add", "subtract", "identity", "increment", "negate", "add"]
                .map(|s| ConvertedNode {
                    name: s.into(),
                    params: Default::default(),
                })
                .to_vec(),
            edges: vec![
                (0, 1),
                (1, 2),
                (0, 2),
                (2, 3),
                (1, 3),
                (3, 4),
                (2, 4),
                (4, 5),
                (3, 5),
            ],
        };
        let request = EvaluationRequest {
            id: 0,
            graph: graph.clone(),
        };
        let result: Result<(), String> = dispatch(
            MultiObjectiveBatch {
                requests: std::slice::from_ref(&request),
                metric_names: &[],
                quality_count: 1,
            },
            |copy| {
                let scored = &copy.requests[0].graph;
                assert_eq!(scored.edges, graph.edges);
                assert_eq!(
                    scored
                        .nodes
                        .iter()
                        .map(|n| n.name.as_str())
                        .collect::<Vec<_>>(),
                    ["identity", "negate", "add", "add", "subtract", "add"]
                );
                let mut again = scored.clone();
                assert_eq!(adapt(&mut again)?, 0);
                Err("dispatch failed".into())
            },
        );
        assert_eq!(result.unwrap_err(), "dispatch failed");
        assert_eq!(request.graph, graph);
        let counts = take();
        assert_eq!(counts["changed_nodes"], 5);
        assert_ne!(counts["raw"], counts["scored"]);
    }
}
