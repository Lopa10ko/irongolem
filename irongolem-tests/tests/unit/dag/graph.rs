use std::sync::Arc;

use irongolem::golem::dag::{
    add_detached, Graph, GraphImpl, GraphNode, LinkedGraphNode, NodeContent, ReconnectType,
};

#[test]
fn test_graph_id() {
    let first = LinkedGraphNode::new(NodeContent::new("n1"));
    let second = LinkedGraphNode::with_parents("n2", vec![first.clone()]);
    let third = LinkedGraphNode::with_parents("n3", vec![first]);
    let final_node = LinkedGraphNode::with_parents("n4", vec![second, third]);
    let right_id = "((/n_n1;)/n_n2;;(/n_n1;)/n_n3;)/n_n4";
    assert_eq!(final_node.read().unwrap().descriptive_id(), right_id);
}

#[test]
fn test_delete_primary_node() {
    let first = LinkedGraphNode::new(NodeContent::new("n1"));
    let second = LinkedGraphNode::new(NodeContent::new("n2"));
    let third = LinkedGraphNode::with_parents("n3", vec![first.clone()]);
    let final_node = LinkedGraphNode::with_parents("n4", vec![second, third]);
    let mut graph = GraphImpl::new(final_node);
    graph.delete_node(&first, ReconnectType::Single);
    assert_eq!(graph.length(), 3);
}

#[test]
fn test_delete_intermediate_node() {
    let first = LinkedGraphNode::new(NodeContent::new("n1"));
    let second = LinkedGraphNode::new(NodeContent::new("n2"));
    let third = LinkedGraphNode::with_parents("n3", vec![first.clone()]);
    let final_node = LinkedGraphNode::with_parents("n4", vec![second, third.clone()]);
    let mut graph = GraphImpl::new(final_node);
    graph.delete_node(&third, ReconnectType::Single);
    assert_eq!(graph.depth(), 2);
}

fn check_child_index_after_delete(mode: ReconnectType, children: &[&str], expected: &[&str]) {
    let parent = LinkedGraphNode::from_name("a");
    let middle = LinkedGraphNode::with_parents("b", vec![parent.clone()]);
    let roots = children
        .iter()
        .map(|&name| LinkedGraphNode::with_parents(name, vec![middle.clone()]))
        .collect();
    let mut graph = GraphImpl::with_roots(roots);

    graph.delete_node(&middle, mode);

    assert_eq!(graph.length(), children.len() + 1);
    assert!(graph.node_children(&middle).is_empty());
    let actual: Vec<_> = graph
        .node_children(&parent)
        .iter()
        .map(|node| node.read().unwrap().content.name.clone())
        .collect();
    assert_eq!(actual, expected);
    let edges: Vec<_> = graph
        .get_edges()
        .into_iter()
        .map(|(from, to)| {
            assert!(Arc::ptr_eq(&from, &parent));
            to.read().unwrap().content.name.clone()
        })
        .collect();
    assert_eq!(edges, expected);
}

#[test]
fn delete_node_single_reconnects_only_one_child() {
    check_child_index_after_delete(ReconnectType::Single, &["c"], &["c"]);
    check_child_index_after_delete(ReconnectType::Single, &["c", "d"], &[]);
}

#[test]
fn delete_node_all_reconnects_every_child() {
    check_child_index_after_delete(ReconnectType::All, &["c"], &["c"]);
    check_child_index_after_delete(ReconnectType::All, &["c", "d"], &["c", "d"]);
}

#[test]
fn delete_node_none_leaves_children_disconnected() {
    check_child_index_after_delete(ReconnectType::None, &["c"], &[]);
    check_child_index_after_delete(ReconnectType::None, &["c", "d"], &[]);
}

#[test]
fn delete_node_preserves_existing_edges_and_child_order() {
    for mode in [
        ReconnectType::Single,
        ReconnectType::All,
        ReconnectType::None,
    ] {
        let parent = LinkedGraphNode::from_name("a");
        let middle = LinkedGraphNode::with_parents("b", vec![parent.clone()]);
        let child = LinkedGraphNode::with_parents("c", vec![parent.clone(), middle.clone()]);
        let sibling = LinkedGraphNode::with_parents("d", vec![parent.clone()]);
        let mut graph = GraphImpl::default();
        graph.add_node(child.clone());
        graph.add_node(sibling.clone());

        graph.delete_node(&middle, mode);

        let children = graph.node_children(&parent);
        assert_eq!(children.len(), 2);
        assert!(Arc::ptr_eq(&children[0], &child));
        assert!(Arc::ptr_eq(&children[1], &sibling));
        assert_eq!(graph.get_edges().len(), 2);
    }
}

#[test]
fn delete_node_all_does_not_restore_a_self_loop() {
    let parent = LinkedGraphNode::from_name("a");
    let middle = LinkedGraphNode::with_parents("b", vec![parent.clone()]);
    let child = LinkedGraphNode::with_parents("c", vec![middle.clone()]);
    let mut graph = GraphImpl::new(child.clone());
    graph.connect_nodes(&middle, &middle);

    graph.delete_node(&middle, ReconnectType::All);

    assert!(graph.node_children(&middle).is_empty());
    let children = graph.node_children(&parent);
    assert_eq!(children.len(), 1);
    assert!(Arc::ptr_eq(&children[0], &child));
    assert_eq!(graph.get_edges().len(), 1);
}

#[test]
fn test_graph_copy_shallow() {
    let root = LinkedGraphNode::new(NodeContent::new("n1"));
    let graph = GraphImpl::new(root);
    let graph_copy = graph.clone();
    assert_ne!(graph.length(), 0);
    assert_eq!(graph.length(), graph_copy.length());
}

#[test]
fn test_add_detached_then_register() {
    let parent = add_detached("p", vec![]);
    let child = add_detached("c", vec![parent.clone()]);
    let mut graph = GraphImpl::default();
    assert_eq!(graph.length(), 0);
    graph.add_node(child);
    assert_eq!(graph.length(), 2);
    assert_eq!(graph.depth(), 2);
}

#[test]
fn deep_clone_preserves_shared_parents_and_cycles_without_aliasing_the_source() {
    let shared = LinkedGraphNode::from_name("shared");
    let left = LinkedGraphNode::with_parents("left", vec![shared.clone()]);
    let right = LinkedGraphNode::with_parents("right", vec![shared.clone()]);
    let root = LinkedGraphNode::with_parents("root", vec![left, right]);
    shared.write().unwrap().nodes_from.push(root.clone());
    let graph = GraphImpl::new(root.clone());
    let copied = graph.deep_clone();
    let nodes = copied.nodes();
    assert_eq!(nodes.len(), 4);
    let cloned_root = nodes[0].clone();
    let parents = cloned_root.read().unwrap().nodes_from.clone();
    let first = parents[0].read().unwrap().nodes_from[0].clone();
    let second = parents[1].read().unwrap().nodes_from[0].clone();
    assert!(Arc::ptr_eq(&first, &second));
    assert!(!Arc::ptr_eq(&first, &shared));
    assert!(Arc::ptr_eq(
        &first.read().unwrap().nodes_from[0],
        &cloned_root
    ));
    assert!(!Arc::ptr_eq(&root, &cloned_root));
    shared.write().unwrap().nodes_from.clear();
    first.write().unwrap().nodes_from.clear();
}
