use crate::golem::dag::ConvertedNode;
use crate::golem::optimisers::EvaluationRequest;

/// One row in metric order, or a failure confined to this graph.
#[derive(Debug)]
pub struct MultiObjectiveResult {
    pub id: usize,
    pub fitness: Result<Vec<f64>, String>,
}

/// One dispatch. A backend can use the graphs directly or pack numeric buffers.
pub struct MultiObjectiveBatch<'a> {
    pub requests: &'a [EvaluationRequest],
    pub metric_names: &'a [String],
    pub quality_count: usize,
}

/// Graph i occupies `offsets[i]..offsets[i+1]` in each buffer. Edges are
/// `[parent, child]` indices local to that graph. Node handles are caller-defined.
#[derive(Debug)]
pub struct PackedGraphs {
    pub ids: Vec<u64>,
    pub nodes: Vec<u32>,
    pub node_offsets: Vec<u32>,
    pub edges: Vec<[u32; 2]>,
    pub edge_offsets: Vec<u32>,
}

impl MultiObjectiveBatch<'_> {
    /// Encode each operation and its parameters as a device-side table index.
    pub fn pack(
        &self,
        mut encode: impl FnMut(&ConvertedNode) -> Result<u32, String>,
    ) -> Result<PackedGraphs, String> {
        let offset = |n| u32::try_from(n).map_err(|_| "Batch exceeds 32-bit device offsets");
        let mut packed = PackedGraphs {
            ids: Vec::with_capacity(self.requests.len()),
            nodes: Vec::new(),
            node_offsets: vec![0],
            edges: Vec::new(),
            edge_offsets: vec![0],
        };
        for request in self.requests {
            let graph = &request.graph;
            graph.validate_dag()?;
            packed.ids.push(request.id as u64);
            for node in &graph.nodes {
                packed.nodes.push(encode(node)?);
            }
            packed.node_offsets.push(offset(packed.nodes.len())?);
            for &(parent, child) in &graph.edges {
                packed.edges.push([offset(parent)?, offset(child)?]);
            }
            packed.edge_offsets.push(offset(packed.edges.len())?);
        }
        Ok(packed)
    }

    /// Convert a row-major matrix, in completion order. The evaluator checks
    /// IDs against the submitted batch and excludes non-finite rows.
    pub fn unpack(&self, ids: &[u64], scores: &[f64]) -> Result<Vec<MultiObjectiveResult>, String> {
        let width = self.metric_names.len();
        if width == 0
            || ids.len() != self.requests.len()
            || ids.len().checked_mul(width) != Some(scores.len())
        {
            return Err("Score matrix dimensions differ from batch layout".into());
        }
        ids.iter()
            .zip(scores.chunks_exact(width))
            .map(|(&id, row)| {
                Ok(MultiObjectiveResult {
                    id: usize::try_from(id).map_err(|_| "Evaluation ID out of range")?,
                    fitness: Ok(row.to_vec()),
                })
            })
            .collect()
    }
}
