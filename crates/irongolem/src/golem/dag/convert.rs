use std::collections::{BTreeMap, HashMap, HashSet};
use std::sync::Arc;

use serde::{Deserialize, Serialize};
use serde_json::Value;

use super::graph_delegate::GraphDelegate;
use super::linked_graph::{Graph, LinkedGraph};
use super::linked_graph_node::{LinkedGraphNode, NodeContent};

#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct ConvertedNode {
    pub name: String,
    pub params: BTreeMap<String, Value>,
}

#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct ConvertedGraph {
    pub nodes: Vec<ConvertedNode>,
    pub edges: Vec<(usize, usize)>,
}

impl ConvertedGraph {
    /// Copies operation data and edges in the graph's node order.
    pub fn from_graph<G: Graph + ?Sized>(graph: &G) -> Result<Self, String> {
        let nodes = graph.nodes();
        let ptr_to_idx: HashMap<_, _> = nodes
            .iter()
            .enumerate()
            .map(|(i, node)| (Arc::as_ptr(node), i))
            .collect();
        let mut converted_nodes = Vec::with_capacity(nodes.len());
        let mut edges = Vec::new();

        for (child, node) in nodes.iter().enumerate() {
            let node = node
                .read()
                .map_err(|_| format!("Cannot read graph node {child}"))?;
            converted_nodes.push(ConvertedNode {
                name: node.content.name.clone(),
                params: node.content.params.clone(),
            });
            for parent in &node.nodes_from {
                let &parent = ptr_to_idx
                    .get(&Arc::as_ptr(parent))
                    .ok_or_else(|| format!("Graph node {child} has a parent outside the graph"))?;
                edges.push((parent, child));
            }
        }

        Ok(Self {
            nodes: converted_nodes,
            edges,
        })
    }

    /// Builds a private linked graph after checking the indexed DAG.
    pub fn to_dag(&self) -> Result<GraphDelegate, String> {
        let parents = self.dag_parents()?;
        let nodes: Vec<_> = self
            .nodes
            .iter()
            .map(|node| {
                LinkedGraphNode::new(NodeContent::with_params(
                    node.name.clone(),
                    node.params.clone(),
                ))
            })
            .collect();
        for (node, parent_indices) in nodes.iter().zip(parents) {
            node.write().unwrap().nodes_from = parent_indices
                .iter()
                .map(|&parent| nodes[parent].clone())
                .collect();
        }

        let mut graph = GraphDelegate::empty();
        *graph.operator_mut() = LinkedGraph::from_linked_nodes(nodes);
        Ok(graph)
    }

    pub(crate) fn validate_dag(&self) -> Result<(), String> {
        self.dag_parents().map(drop)
    }

    fn dag_parents(&self) -> Result<Vec<Vec<usize>>, String> {
        let count = self.nodes.len();
        if count == 0 {
            return Err("Graph has no nodes".into());
        }

        let mut parents = vec![Vec::new(); count];
        let mut children = vec![Vec::new(); count];
        let mut edges = HashSet::with_capacity(self.edges.len());
        for &(parent, child) in &self.edges {
            if parent >= count || child >= count {
                return Err(format!(
                    "Graph edge ({parent}, {child}) has an invalid endpoint"
                ));
            }
            if !edges.insert((parent, child)) {
                return Err(format!("Graph has duplicate edge ({parent}, {child})"));
            }
            parents[child].push(parent);
            children[parent].push(child);
        }

        let mut incoming: Vec<_> = parents.iter().map(Vec::len).collect();
        let mut ready: Vec<_> = (0..count).filter(|&node| incoming[node] == 0).collect();
        let mut visited = 0;
        while let Some(node) = ready.pop() {
            visited += 1;
            for &child in &children[node] {
                incoming[child] -= 1;
                if incoming[child] == 0 {
                    ready.push(child);
                }
            }
        }
        if visited != count {
            return Err("Graph has a cycle".into());
        }

        let mut reachable = vec![false; count];
        reachable[0] = true;
        let mut pending = vec![0];
        while let Some(node) = pending.pop() {
            for &neighbour in parents[node].iter().chain(&children[node]) {
                if !reachable[neighbour] {
                    reachable[neighbour] = true;
                    pending.push(neighbour);
                }
            }
        }
        if reachable.contains(&false) {
            return Err("Graph has disconnected nodes".into());
        }
        Ok(parents)
    }
}

pub fn graph_structure_as_digraph<G: Graph + ?Sized>(graph: &G) -> ConvertedGraph {
    ConvertedGraph::from_graph(graph).expect("Could not read the graph structure")
}

fn nodes_match(a: &ConvertedNode, b: &ConvertedNode) -> bool {
    a.name == b.name && a.params == b.params
}

fn mapping_cost(g1: &ConvertedGraph, g2: &ConvertedGraph, mapping: &[Option<usize>]) -> u32 {
    let mut cost = 0u32;

    for (i, target) in mapping.iter().enumerate() {
        match target {
            None => cost += 1,
            Some(j) => {
                if !nodes_match(&g1.nodes[i], &g2.nodes[*j]) {
                    cost += 1;
                }
            }
        }
    }

    let used: HashSet<usize> = mapping.iter().filter_map(|m| *m).collect();
    cost += (g2.nodes.len().saturating_sub(used.len())) as u32;

    let mut mapped_edges: HashSet<(usize, usize)> = HashSet::new();
    for &(p, c) in &g1.edges {
        match (
            mapping.get(p).copied().flatten(),
            mapping.get(c).copied().flatten(),
        ) {
            (Some(pj), Some(cj)) => {
                mapped_edges.insert((pj, cj));
            }
            _ => cost += 1,
        }
    }

    let g2_edges: HashSet<(usize, usize)> = g2.edges.iter().copied().collect();
    cost += mapped_edges.symmetric_difference(&g2_edges).count() as u32;

    cost
}

fn enumerate_mappings(
    g1: &ConvertedGraph,
    g2: &ConvertedGraph,
    idx: usize,
    mapping: &mut [Option<usize>],
    used: &mut HashSet<usize>,
    best: &mut u32,
) {
    if idx == mapping.len() {
        let cost = mapping_cost(g1, g2, mapping);
        *best = (*best).min(cost);
        return;
    }

    mapping[idx] = None;
    enumerate_mappings(g1, g2, idx + 1, mapping, used, best);

    for j in 0..g2.nodes.len() {
        if used.insert(j) {
            mapping[idx] = Some(j);
            enumerate_mappings(g1, g2, idx + 1, mapping, used, best);
            mapping[idx] = None;
            used.remove(&j);
        }
    }
}

pub fn graph_edit_distance(g1: &ConvertedGraph, g2: &ConvertedGraph) -> u32 {
    if g1.nodes.is_empty() && g2.nodes.is_empty() {
        return 0;
    }

    let mut mapping = vec![None; g1.nodes.len()];
    let mut used = HashSet::new();
    let mut best = u32::MAX;
    enumerate_mappings(g1, g2, 0, &mut mapping, &mut used, &mut best);
    best
}
