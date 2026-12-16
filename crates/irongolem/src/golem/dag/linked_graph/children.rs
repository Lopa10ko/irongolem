//! Keep small edits in the packed reverse edge list. Bound shifting on large graphs.
use super::{node_ptr, LinkedGraphNode};
use std::collections::{HashMap, HashSet};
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

const PACKED_EDIT_LIMIT: usize = 64;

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

    pub(super) fn register(&mut self, parent: usize, child: &Node) {
        if let Self::Packed(edges) = self {
            if edges.len() < PACKED_EDIT_LIMIT {
                let end = edges.partition_point(|edge| edge.0 <= parent);
                if !edges[..end]
                    .iter()
                    .rev()
                    .take_while(|e| e.0 == parent)
                    .any(|e| Arc::ptr_eq(&e.1, child))
                {
                    edges.insert(end, (parent, child.clone()));
                }
                return;
            }
        }
        let children = self.edit().entry(parent).or_default();
        if !children.iter().any(|c| Arc::ptr_eq(c, child)) {
            children.push(child.clone());
        }
    }

    pub(super) fn remove(&mut self, parent: usize, child: Option<&Node>) {
        if let Self::Packed(edges) = self {
            if edges.len() <= PACKED_EDIT_LIMIT {
                edges.retain(|(p, c)| *p != parent || child.is_some_and(|x| !Arc::ptr_eq(x, c)));
                return;
            }
        }
        let map = self.edit();
        if let Some(child) = child {
            if let Some(rows) = map.get_mut(&parent) {
                rows.retain(|c| !Arc::ptr_eq(c, child));
            }
        } else {
            map.remove(&parent);
        }
    }

    pub(super) fn remove_subtree(&mut self, removed: &HashSet<usize>) {
        match self {
            Self::Packed(edges) => {
                edges.retain(|(p, c)| !removed.contains(p) && !removed.contains(&node_ptr(c)))
            }
            Self::Editable(map) => map.retain(|p, children| {
                children.retain(|c| !removed.contains(&node_ptr(c)));
                !removed.contains(p) && !children.is_empty()
            }),
        }
    }

    fn edit(&mut self) -> &mut HashMap<usize, Vec<Node>> {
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
