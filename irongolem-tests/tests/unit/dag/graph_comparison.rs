//! graph_comparison

use test_support::fixtures::{equality_cases, non_equality_cases};

#[test]
fn test_equality_cases() {
    for (left, right) in equality_cases() {
        assert_eq!(left, right);
        assert_eq!(right, left);
    }
}

#[test]
fn test_non_equality_cases() {
    for (left, right) in non_equality_cases() {
        assert_ne!(left, right);
        assert_ne!(right, left);
    }
}

use irongolem::{Graph, GraphDelegate, GraphNode, LinkedGraphNode as Node, NodeContent};
use std::collections::HashSet;
use std::sync::{Arc, RwLock};

type Link = Arc<RwLock<Node>>;

fn fork(name: &str, parents: Vec<Link>) -> GraphDelegate {
    GraphDelegate::new(Node::with_parents(name, parents))
}

// Independent of optimized root discovery and comparison.
fn legacy(graph: &GraphDelegate) -> HashSet<String> {
    graph
        .nodes()
        .iter()
        .filter(|node| graph.node_children(node).is_empty())
        .map(|node| node.read().unwrap().descriptive_id())
        .collect()
}

fn check(left: &GraphDelegate, right: &GraphDelegate, expected: bool) {
    assert_eq!(legacy(left) == legacy(right), expected);
    assert_eq!(left == right, expected);
    assert_eq!(right.graphs_equal(left), expected);
}

#[test]
fn sets_of_roots_and_multisets_of_parents_are_different_rules() {
    let a = Node::from_name("a");
    let b = Node::from_name("b");
    let left = fork("m", vec![a.clone(), b.clone(), a.clone()]);
    let right = fork(
        "m",
        vec![Node::from_name("a"), Node::from_name("a"), b.clone()],
    );
    check(&left, &right, true);
    check(&left, &fork("m", vec![a.clone(), b.clone()]), false);
    let outputs = GraphDelegate::with_roots(vec![a.clone(), b.clone()]);
    let others = GraphDelegate::with_roots(vec![b, Node::from_name("a"), a]);
    check(&outputs, &others, true);
    assert_ne!(outputs.descriptive_id(), others.descriptive_id());
}

#[test]
fn arbitrary_labels_and_parameters_keep_the_old_description_rule() {
    check(
        &fork("m", vec![Node::from_name("a;;/n_b")]),
        &fork("m", vec![Node::from_name("b"), Node::from_name("a")]),
        true,
    );
    let a = Node::with_uid("x".to_string(), NodeContent::new(""));
    let b = Node::from_name("x");
    let left = GraphDelegate::new(a.clone());
    let right = GraphDelegate::new(b.clone());
    check(&left, &right, true);
    a.write()
        .unwrap()
        .content
        .extra
        .insert("ignored".into(), 42.into());
    check(&left, &right, true);
    a.write()
        .unwrap()
        .content
        .params
        .insert("p".into(), 42.into());
    check(&left, &right, false);
    let rendered = a.read().unwrap().description();
    b.write().unwrap().content.name = rendered[2..].to_string();
    check(&left, &right, true);
    a.write()
        .unwrap()
        .content
        .params
        .insert("p".into(), 43.into());
    check(&left, &right, false);
}

#[test]
fn edits_and_repeated_uids_are_observed_without_stale_results() {
    let a = Node::from_name("a");
    let root = Node::with_parents("m", vec![a.clone()]);
    let g = GraphDelegate::new(root.clone());
    let original = g.deep_clone();
    check(&g, &original, true);
    root.write().unwrap().nodes_from.clear();
    check(&g, &original, false);
    check(
        &g,
        &GraphDelegate::with_roots(vec![Node::from_name("a"), Node::from_name("m")]),
        true,
    );
    root.write().unwrap().nodes_from.push(a.clone());
    check(&g, &original, true);
    a.write().unwrap().uid = root.read().unwrap().uid.clone();
    check(&g, &original, false);
    let alias = Node::with_uid(root.read().unwrap().uid.clone(), NodeContent::new("other"));
    let other = Node::with_uid(root.read().unwrap().uid.clone(), NodeContent::new("m"));
    other.write().unwrap().nodes_from.push(alias);
    check(&g, &GraphDelegate::new(other), true);
}

#[test]
fn cycle_markers_are_path_local_and_rootless_components_disappear() {
    let a = Node::from_name("a");
    let b = Node::with_parents("b", vec![a.clone()]);
    a.write().unwrap().nodes_from.push(b.clone());
    let cycle = GraphDelegate::new(a.clone());
    check(&cycle, &GraphDelegate::empty(), true);
    let through_a = fork("out", vec![a.clone(), b.clone()]);
    let through_b = fork("out", vec![b.clone(), a.clone()]);
    check(&through_a, &through_b, true);
    check(&through_a, &fork("out", vec![a.clone()]), false);
    a.write().unwrap().nodes_from.clear();
}

#[test]
fn generated_dags_match_the_description_oracle() {
    let mut cases = Vec::new();
    for seed in 0..64 {
        let mut nodes: Vec<Link> = Vec::new();
        for i in 0..=seed % 7 {
            let parents = (0..i)
                .filter(|j| (seed + i * 3 + j * 5) % 4 < 2)
                .map(|j| nodes[j].clone())
                .collect();
            let node = Node::with_parents(["a", "b", "a", "界"][(i + seed) % 4], parents);
            nodes.push(node);
        }
        let g = GraphDelegate::with_roots(nodes);
        let copy = g.deep_clone();
        for n in copy.nodes() {
            n.write().unwrap().nodes_from.reverse();
        }
        cases.push(g);
        cases.push(copy);
    }
    let ids: Vec<_> = cases.iter().map(legacy).collect();
    for (i, left) in cases.iter().enumerate() {
        for (j, right) in cases[..=i].iter().enumerate() {
            assert_eq!(left == right, ids[i] == ids[j], "{i}, {j}");
        }
    }
}

#[test]
fn indexed_children_and_direct_parent_edits_agree_with_the_old_root_scan() {
    let source = Node::from_name("a");
    let prior = Node::with_parents("b", vec![source.clone()]);
    let mut g = GraphDelegate::new(prior.clone());
    let updated = Node::from_name("c");
    g.update_node(&prior, &updated);
    let check_roots = || {
        let expected: Vec<_> = g
            .nodes()
            .into_iter()
            .filter(|node| g.node_children(node).is_empty())
            .map(|n| Arc::as_ptr(&n))
            .collect();
        assert_eq!(
            g.root_nodes().iter().map(Arc::as_ptr).collect::<Vec<_>>(),
            expected
        );
    };
    check_roots();
    updated.write().unwrap().nodes_from.clear();
    check_roots();
    prior.write().unwrap().nodes_from.clear();
    check_roots();
    updated.write().unwrap().nodes_from.push(source);
    check_roots();
}
