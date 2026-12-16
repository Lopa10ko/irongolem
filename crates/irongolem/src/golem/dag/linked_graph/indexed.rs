//! Private, short-lived topology for a single operation exchange.
use super::{node_ptr, ChildIndex, LinkedGraph, LinkedGraphNode};
use std::collections::HashMap;
use std::sync::{Arc, RwLock};

type Node = Arc<RwLock<LinkedGraphNode>>;

// One population owns the scratch space. Only numbers survive an attempt.
#[derive(Default)]
pub(crate) struct IndexBuffers {
    indices: HashMap<usize, usize>,
    offsets: Vec<usize>,
    parents: Vec<usize>,
    last_child: Vec<usize>,
    state: Vec<u8>,
    stack: Vec<(usize, usize)>,
    order: Vec<usize>,
}

pub(crate) struct IndexedDag<'a> {
    nodes: &'a [Node],
    offsets: &'a [usize],
    parents: &'a [usize],
    order: &'a [usize],
    pub(crate) choices: &'a mut Vec<usize>,
}

impl IndexBuffers {
    fn reset(&mut self, n: usize) {
        self.indices.clear();
        self.offsets.clear();
        self.parents.clear();
        self.last_child.clear();
        self.last_child.resize(n, usize::MAX);
        self.state.clear();
        self.state.resize(n, 0);
        self.order.clear();
        self.stack.clear();
    }

    // Same preorder as sort_nodes. Reaching every node from one root also
    // proves connectivity and excludes isolated nodes except a singleton.
    fn visit(&mut self, root: usize) -> Option<()> {
        self.stack.push((root, 0));
        self.state[root] = 1;
        self.order.push(root);
        while let Some((i, next)) = self.stack.last_mut() {
            let at = self.offsets[*i] + *next;
            if at == self.offsets[*i + 1] {
                self.state[*i] = 2;
                self.stack.pop();
                continue;
            }
            *next += 1;
            let j = self.parents[at];
            match self.state[j] {
                1 => return None,
                2 => continue,
                _ => {
                    self.state[j] = 1;
                    self.order.push(j);
                    self.stack.push((j, 0));
                }
            }
        }
        (self.order.len() == self.state.len()).then_some(())
    }
}

impl<'a> IndexedDag<'a> {
    pub(crate) fn read(graph: &'a LinkedGraph, buf: &'a mut IndexBuffers) -> Option<Self> {
        let nodes = &graph.nodes;
        buf.reset(nodes.len());
        buf.indices.extend(
            nodes
                .iter()
                .enumerate()
                .map(|(i, node)| (node_ptr(node), i)),
        );
        buf.offsets.push(0);
        for (i, node) in nodes.iter().enumerate() {
            for p in &node.read().unwrap().nodes_from {
                let j = *buf.indices.get(&node_ptr(p))?;
                // Linked update deduplicates incoming edges on the exchanged node.
                if buf.last_child[j] == i {
                    return None;
                }
                buf.last_child[j] = i;
                buf.parents.push(j);
            }
            buf.offsets.push(buf.parents.len());
        }
        let mut roots = (0..nodes.len()).filter(|&i| buf.last_child[i] == usize::MAX);
        let root = roots.next()?;
        if roots.next().is_some() {
            return None;
        }
        buf.visit(root)?;
        Some(Self {
            nodes,
            offsets: &buf.offsets,
            parents: &buf.parents,
            order: &buf.order,
            // Child marks are dead once the root has been found.
            choices: &mut buf.last_child,
        })
    }

    fn incoming(&self, i: usize) -> &[usize] {
        &self.parents[self.offsets[i]..self.offsets[i + 1]]
    }

    pub(crate) fn nodes(&self) -> &'a [Node] {
        self.nodes
    }

    pub(crate) fn materialize(self, edit: Option<(usize, Node)>) -> LinkedGraph {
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
                }
            } else {
                nodes.push(copy());
            }
        }
        let mut children_index = Vec::with_capacity(
            self.parents.len() + edit.as_ref().map_or(0, |(i, _)| self.incoming(*i).len()),
        );
        let mut link = |i: usize, child: &Node| {
            let links = self
                .incoming(i)
                .iter()
                .map(|&p| {
                    children_index.push((node_ptr(&nodes[p]), child.clone()));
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
            if self.order.iter().copied().ne(0..nodes.len()) {
                nodes = self.order.iter().map(|&i| nodes[i].clone()).collect();
            }
        }
        LinkedGraph {
            nodes,
            children_index: ChildIndex::packed(children_index),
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
        let mut buf = IndexBuffers::default();
        let index = IndexedDag::read(&g, &mut buf).unwrap();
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
    fn scratch_reuses_capacity_without_keeping_graphs_alive() {
        let mut buf = IndexBuffers::default();
        let capacities = |b: &IndexBuffers| {
            [
                b.indices.capacity(),
                b.offsets.capacity(),
                b.parents.capacity(),
                b.last_child.capacity(),
                b.order.capacity(),
                b.stack.capacity(),
                b.state.capacity(),
            ]
        };
        let mut sizes = None;
        for n in [64, 1, 17, 64] {
            let mut root = LinkedGraphNode::from_name("source");
            for _ in 1..n {
                root = LinkedGraphNode::with_parents("op", vec![root]);
            }
            let weak = Arc::downgrade(&root);
            let graph = LinkedGraph::new(root);
            let dag = IndexedDag::read(&graph, &mut buf).unwrap();
            assert_eq!(dag.order.len(), n);
            assert_eq!(dag.parents.len(), n - 1);
            dag.choices.fill(0);
            drop(graph);
            assert!(weak.upgrade().is_none());
            assert_eq!(
                *sizes.get_or_insert_with(|| capacities(&buf)),
                capacities(&buf)
            );
        }
    }

    #[test]
    fn unsupported_topologies_fall_back_before_an_edit() {
        let leaf = LinkedGraphNode::from_name("a");
        let root = LinkedGraphNode::with_parents("b", vec![leaf.clone()]);
        let g = LinkedGraph::new(root.clone());
        let mut buf = IndexBuffers::default();
        assert!(IndexedDag::read(&g, &mut buf).is_some());
        root.write().unwrap().nodes_from.push(leaf.clone());
        assert!(IndexedDag::read(&g, &mut buf).is_none());
        root.write().unwrap().nodes_from.pop();
        leaf.write().unwrap().nodes_from.push(leaf.clone());
        assert!(IndexedDag::read(&g, &mut buf).is_none());
        leaf.write().unwrap().nodes_from.clear();
        root.write()
            .unwrap()
            .nodes_from
            .push(LinkedGraphNode::from_name("external"));
        assert!(IndexedDag::read(&g, &mut buf).is_none());
    }
}
