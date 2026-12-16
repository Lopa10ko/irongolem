//! Graph copies keep a contiguous reverse edge list until an edit needs the map.
use super::{node_ptr, LinkedGraphNode};
use std::collections::HashMap;
use std::sync::{Arc, RwLock};

type Node = Arc<RwLock<LinkedGraphNode>>;

#[derive(Debug)]
pub(super) enum ChildIndex {
    Editable(HashMap<usize, Vec<Node>>),
    Packed(Vec<(usize, Node)>),
}

impl Default for ChildIndex {
    fn default() -> Self {
        Self::Editable(HashMap::new())
    }
}

impl ChildIndex {
    pub(super) fn from_nodes(nodes: &[Node]) -> Self {
        let mut edges = Vec::with_capacity(nodes.len());
        for child in nodes {
            for parent in &child.read().unwrap().nodes_from {
                edges.push((node_ptr(parent), child.clone()));
            }
        }
        Self::packed(edges)
    }

    pub(super) fn packed(mut edges: Vec<(usize, Node)>) -> Self {
        // Stable grouping preserves child registration order. Repeated links
        // from the same child are adjacent and register that child only once.
        edges.sort_by_key(|edge| edge.0);
        edges.dedup_by(|a, b| a.0 == b.0 && Arc::ptr_eq(&a.1, &b.1));
        Self::Packed(edges)
    }

    pub(super) fn children(&self, parent: usize) -> impl Iterator<Item = &Node> {
        let (list, edges): (&[Node], &[(usize, Node)]) = match self {
            Self::Editable(map) => (map.get(&parent).map_or(&[], Vec::as_slice), &[]),
            Self::Packed(edges) => {
                let start = edges.partition_point(|edge| edge.0 < parent);
                (&[], &edges[start..])
            }
        };
        list.iter().chain(
            edges
                .iter()
                .take_while(move |edge| edge.0 == parent)
                .map(|edge| &edge.1),
        )
    }

    pub(super) fn edit(&mut self) -> &mut HashMap<usize, Vec<Node>> {
        if let Self::Packed(edges) = self {
            let mut map = HashMap::with_capacity(edges.len());
            for (p, child) in edges.drain(..) {
                map.entry(p).or_insert_with(Vec::new).push(child);
            }
            *self = Self::Editable(map);
        }
        let Self::Editable(map) = self else {
            unreachable!()
        };
        map
    }
}
