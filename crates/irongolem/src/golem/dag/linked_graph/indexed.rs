//! Private, short-lived topology for a single operation exchange.
use super::{node_ptr, LinkedGraph, LinkedGraphNode};
use std::collections::HashMap;
use std::sync::{Arc, RwLock};

type Node = Arc<RwLock<LinkedGraphNode>>;

pub(crate) struct IndexedDag<'a> {
    nodes: &'a [Node],
    offsets: Vec<usize>,
    parents: Vec<usize>,
    children: Vec<usize>,
    order: Vec<usize>,
}

impl<'a> IndexedDag<'a> {
    pub(crate) fn read(graph: &'a LinkedGraph) -> Option<Self> {
        let nodes = &graph.nodes;
        let n = nodes.len();
        let indices: HashMap<_, _> = nodes
            .iter()
            .enumerate()
            .map(|(i, node)| (node_ptr(node), i))
            .collect();
        let mut offsets = Vec::with_capacity(n + 1);
        let mut parents = Vec::with_capacity(n);
        let mut children = vec![0; n];
        let mut last_child = vec![usize::MAX; n];
        offsets.push(0);
        for (i, node) in nodes.iter().enumerate() {
            for p in &node.read().unwrap().nodes_from {
                let j = *indices.get(&node_ptr(p))?;
                // Linked update deduplicates incoming edges on the exchanged node.
                if last_child[j] == i {
                    return None;
                }
                last_child[j] = i;
                children[j] += 1;
                parents.push(j);
            }
            offsets.push(parents.len());
        }
        let mut roots = (0..n).filter(|&i| children[i] == 0);
        let root = roots.next()?;
        if roots.next().is_some() {
            return None;
        }
        let mut dag = Self {
            nodes,
            offsets,
            parents,
            children,
            order: Vec::with_capacity(n),
        };
        dag.visit(root)?;
        Some(dag)
    }

    fn incoming(&self, i: usize) -> &[usize] {
        &self.parents[self.offsets[i]..self.offsets[i + 1]]
    }

    // Same preorder as sort_nodes. Reaching every node from one root also
    // proves connectivity and excludes isolated nodes except a singleton.
    fn visit(&mut self, root: usize) -> Option<()> {
        let mut state = vec![0u8; self.nodes.len()];
        let mut stack = Vec::with_capacity(self.nodes.len());
        stack.push((root, 0));
        state[root] = 1;
        self.order.push(root);
        while let Some((i, next)) = stack.last_mut() {
            if let Some(&j) = self.incoming(*i).get(*next) {
                *next += 1;
                match state[j] {
                    1 => return None,
                    2 => continue,
                    _ => {
                        state[j] = 1;
                        self.order.push(j);
                        stack.push((j, 0));
                    }
                }
            } else {
                state[*i] = 2;
                stack.pop();
            }
        }
        (self.order.len() == self.nodes.len()).then_some(())
    }

    pub(crate) fn nodes(&self) -> &[Node] {
        self.nodes
    }

    pub(crate) fn materialize(mut self, edit: Option<(usize, Node)>) -> LinkedGraph {
        let mut displaced = None;
        let mut nodes = Vec::with_capacity(self.nodes.len());
        for (i, source) in self.nodes.iter().enumerate() {
            let copy = || LinkedGraphNode::new(source.read().unwrap().content.clone());
            if let Some((_, replacement)) = edit.as_ref().filter(|(index, _)| *index == i) {
                nodes.push(replacement.clone());
                // update_node leaves a displaced non-primary visible to its
                // parents via node_children, in the original child order.
                if self.offsets[i] != self.offsets[i + 1] {
                    displaced = Some(copy());
                    for &p in &self.parents[self.offsets[i]..self.offsets[i + 1]] {
                        self.children[p] += 1;
                    }
                }
            } else {
                nodes.push(copy());
            }
        }
        let mut children_index = HashMap::with_capacity(nodes.len() - 1);
        let mut link = |i: usize, child: &Node| {
            let links = self
                .incoming(i)
                .iter()
                .map(|&p| {
                    children_index
                        .entry(node_ptr(&nodes[p]))
                        .or_insert_with(|| Vec::with_capacity(self.children[p]))
                        .push(child.clone());
                    nodes[p].clone()
                })
                .collect();
            child.write().unwrap().nodes_from = links;
        };
        for (i, node) in nodes.iter().enumerate() {
            if edit.as_ref().is_some_and(|(index, _)| *index == i) {
                if let Some(old) = &displaced {
                    link(i, old);
                }
            } else {
                link(i, node);
            }
        }
        // Only a successful exchange reorders nodes.
        if let Some((index, replacement)) = edit {
            link(index, &replacement);
            nodes = self.order.into_iter().map(|i| nodes[i].clone()).collect();
        }
        LinkedGraph {
            nodes,
            children_index,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::golem::dag::Graph;

    #[test]
    fn primary_exchange_uses_the_factory_node_and_keeps_sharing() {
        let leaf = LinkedGraphNode::from_name("a");
        let branch = LinkedGraphNode::with_parents("b", vec![leaf.clone()]);
        let g = LinkedGraph::new(LinkedGraphNode::with_parents(
            "c",
            vec![branch, leaf.clone()],
        ));
        let index = IndexedDag::read(&g).unwrap();
        assert_eq!(index.parents, [1, 2, 2]);
        assert_eq!(index.order, [0, 1, 2]);
        let new = LinkedGraphNode::from_name("x");
        let child = index.materialize(Some((2, new.clone())));
        assert_eq!(child.node_children(&new).len(), 2);
        assert!(Arc::ptr_eq(&child.nodes()[2], &new));
        assert_eq!(g.node_children(&leaf).len(), 2);
        for n in child.nodes() {
            assert!(g.nodes().iter().all(|p| !Arc::ptr_eq(&n, p)));
        }
    }

    #[test]
    fn unsupported_topologies_fall_back_before_an_edit() {
        let leaf = LinkedGraphNode::from_name("a");
        let root = LinkedGraphNode::with_parents("b", vec![leaf.clone()]);
        let g = LinkedGraph::new(root.clone());
        assert!(IndexedDag::read(&g).is_some());
        root.write().unwrap().nodes_from.push(leaf.clone());
        assert!(IndexedDag::read(&g).is_none());
        root.write().unwrap().nodes_from.pop();
        leaf.write().unwrap().nodes_from.push(leaf.clone());
        assert!(IndexedDag::read(&g).is_none());
        leaf.write().unwrap().nodes_from.clear();
        root.write()
            .unwrap()
            .nodes_from
            .push(LinkedGraphNode::from_name("external"));
        assert!(IndexedDag::read(&g).is_none());
    }
}
