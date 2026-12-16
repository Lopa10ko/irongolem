//! Exact equality for the set of unordered expressions at the outputs.
//! IDs are local to one comparison. No node is assumed to stay immutable.

use std::{
    collections::{HashMap, HashSet},
    sync::{Arc, RwLock},
};

use super::{GraphNode, LinkedGraphNode};

type Node = Arc<RwLock<LinkedGraphNode>>;
type Classes = HashMap<(String, Vec<usize>), usize>;

enum Step {
    Enter(Node),
    Finish {
        ptr: usize,
        label: String,
        start: usize,
    },
}

fn classify(roots: &[Node], classes: &mut Classes) -> Option<Vec<usize>> {
    let mut memo = HashMap::new();
    let mut uids = HashSet::new();
    let mut ids = Vec::new();
    let mut stack = Vec::new();
    for root in roots {
        stack.push(Step::Enter(root.clone()));
        while let Some(step) = stack.pop() {
            match step {
                Step::Enter(node) => {
                    let ptr = Arc::as_ptr(&node) as usize;
                    if let Some(&id) = memo.get(&ptr) {
                        if id == 0 {
                            // A back edge needs the legacy path-local cycle marker.
                            return None;
                        }
                        ids.push(id);
                        continue;
                    }
                    let node = node.read().unwrap();
                    let label = node.description();
                    // The text format has no escaping. A label can impersonate
                    // part of the parent list. UID aliases also depend on the path.
                    if label.contains(['(', ')', ';']) || !uids.insert(node.uid.clone()) {
                        return None;
                    }
                    memo.insert(ptr, 0);
                    stack.push(Step::Finish {
                        ptr,
                        label,
                        start: ids.len(),
                    });
                    stack.extend(node.nodes_from.iter().cloned().map(Step::Enter));
                }
                Step::Finish { ptr, label, start } => {
                    let mut parents = ids.split_off(start);
                    parents.sort_unstable();
                    let next = classes.len() + 1;
                    // HashMap checks the complete key, including repeated parents.
                    let id = *classes.entry((label, parents)).or_insert(next);
                    memo.insert(ptr, id);
                    ids.push(id);
                }
            }
        }
    }
    ids.sort_unstable();
    ids.dedup();
    Some(ids)
}

fn descriptions(roots: &[Node]) -> HashSet<String> {
    roots
        .iter()
        .map(|n| n.read().unwrap().descriptive_id())
        .collect()
}

pub(super) fn same_roots(left: &[Node], right: &[Node]) -> bool {
    if left.is_empty() || right.is_empty() {
        return left.is_empty() && right.is_empty();
    }
    if let ([a], [b]) = (left, right) {
        if Arc::ptr_eq(a, b) {
            return true;
        }
    }
    let mut classes = Classes::new();
    if let Some(a) = classify(left, &mut classes) {
        if let Some(b) = classify(right, &mut classes) {
            return a == b;
        }
    }
    descriptions(left) == descriptions(right)
}

// A verified edit often changes the output operation or its unary tail.
// Equal unary descriptions wrap their parent's text identically. A different
// final component after the last slash proves inequality even when deeper
// labels use the legacy unescaped syntax.
fn unary_step(node: &Node, seen: &mut HashSet<String>) -> Option<(String, Option<Node>)> {
    let n = node.read().unwrap();
    if !seen.insert(n.uid.clone()) {
        return None;
    }
    let label = n.description();
    if label.contains('/') {
        return None;
    }
    let next = match n.nodes_from.as_slice() {
        [parent] => Some(parent.clone()),
        _ => None,
    };
    Some((label, next))
}

pub(crate) fn same_candidate(a: &super::GraphDelegate, b: &super::GraphDelegate) -> bool {
    use super::Graph;
    if std::ptr::eq(a, b) {
        return true;
    }
    let left = a.root_nodes();
    let right = b.root_nodes();
    if let ([x], [y]) = (left.as_slice(), right.as_slice()) {
        let (mut x, mut y) = (x.clone(), y.clone());
        let (mut seen_x, mut seen_y) = (HashSet::new(), HashSet::new());
        while let (Some((lx, px)), Some((ly, py))) =
            (unary_step(&x, &mut seen_x), unary_step(&y, &mut seen_y))
        {
            if lx != ly {
                return false;
            }
            let (Some(px), Some(py)) = (px, py) else {
                break;
            };
            (x, y) = (px, py);
        }
    }
    // A fork can reorder parents. Keep the original roots for UID path checks.
    same_roots(&left, &right)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::golem::dag::{Graph, LinkedGraph};

    #[test]
    fn intern_each_shared_layer_once() {
        let tower = || {
            let mut n = LinkedGraphNode::from_name("leaf");
            for _ in 0..64 {
                n = LinkedGraphNode::with_parents("sum", vec![n.clone(), n]);
            }
            n
        };
        let mut classes = Classes::new();
        let a = tower();
        let b = tower();
        assert_eq!(
            classify(std::slice::from_ref(&a), &mut classes),
            Some(vec![65])
        );
        assert_eq!(
            classify(std::slice::from_ref(&b), &mut classes),
            Some(vec![65])
        );
        assert_eq!(classes.len(), 65);
        assert!(same_roots(&[a], &[b]));
    }

    #[test]
    fn a_deep_chain_uses_an_explicit_stack() {
        let build = || {
            let mut nodes = vec![LinkedGraphNode::from_name("a")];
            for i in 0..4096 {
                nodes.push(LinkedGraphNode::with_parents(
                    "link",
                    vec![nodes[i].clone()],
                ));
            }
            LinkedGraph::from_linked_nodes(nodes)
        };
        let a = build();
        let b = build();
        assert!(a.graphs_equal(&b));
        for g in [a, b] {
            for n in g.nodes() {
                n.write().unwrap().nodes_from.clear();
            }
        }
    }
    #[test]
    fn operator_shortcuts_match_root_descriptions() {
        use crate::golem::dag::GraphDelegate;
        let mut cases = Vec::new();
        for name in ["a", "b", "a/n_b", "a;;/n_b", ""] {
            for depth in 0..=4 {
                let mut n = LinkedGraphNode::from_name(name);
                for i in 0..depth {
                    let p = LinkedGraphNode::with_parents("tail", vec![n.clone()]);
                    if i == 2 {
                        p.write().unwrap().uid = n.read().unwrap().uid.clone();
                    }
                    n = p;
                }
                cases.push(GraphDelegate::new(n));
            }
        }
        let fork = |a, b| {
            GraphDelegate::new(LinkedGraphNode::with_parents(
                "m",
                vec![LinkedGraphNode::from_name(a), LinkedGraphNode::from_name(b)],
            ))
        };
        cases.push(fork("a", "b"));
        cases.push(fork("b", "a"));
        cases.push(GraphDelegate::empty());
        for a in &cases {
            for b in &cases {
                assert_eq!(same_candidate(a, b), a == b);
            }
        }
    }
}
