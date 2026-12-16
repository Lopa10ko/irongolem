//! Arithmetic DAG regression for the Spec 015 batch interface.
//! A primary unary operation reads x. Binary operands follow edge order.
//! The CPU control is portable. Metal dispatch requires macOS.

use super::{CpuEvaluator, MultiObjectiveBatch, MultiObjectiveResult, PackedGraphs};
use rayon::prelude::*;

#[cfg(target_os = "macos")]
mod runtime;
#[cfg(target_os = "macos")]
pub use runtime::{devices, DispatchStats, MetalDevice, MetalEvaluator};
#[cfg(test)]
mod tests;

const MAX_NODES: usize = 32;
const LANES: usize = 256;
const OPS: [&str; 9] = [
    "identity",
    "square",
    "double",
    "increment",
    "half",
    "negate",
    "add",
    "subtract",
    "multiply",
];

/// Input and target pairs shared by both controls, in the same precision.
pub struct RegressionData {
    samples: Vec<[f32; 2]>,
}

impl RegressionData {
    pub fn new(samples: Vec<[f32; 2]>) -> Result<Self, String> {
        if samples.is_empty() || samples.iter().flatten().any(|v| !v.is_finite()) {
            return Err("Expected nonempty finite input and target pairs".into());
        }
        Ok(Self { samples })
    }

    /// Evaluate the same instructions and reduction tree without a GPU.
    pub fn evaluate_cpu(
        &self,
        pool: &CpuEvaluator,
        batch: MultiObjectiveBatch<'_>,
    ) -> Result<Vec<MultiObjectiveResult>, String> {
        let graphs = compile(&batch)?;
        Ok(pool.0.install(|| {
            graphs
                .node_offsets
                .par_windows(2)
                .enumerate()
                .map(|(i, bounds)| {
                    let ops = &graphs.nodes[bounds[0] as usize..bounds[1] as usize];
                    let loss = self.loss(ops);
                    MultiObjectiveResult {
                        id: batch.requests[i].id,
                        fitness: if loss.is_finite() {
                            Ok(vec![loss as f64, ops.len() as f64])
                        } else {
                            Err("Non-finite regression loss".into())
                        },
                    }
                })
                .collect::<Vec<_>>()
        }))
    }

    fn loss(&self, ops: &[u32]) -> f32 {
        let mut slots = [[0f32; LANES]; MAX_NODES + 1];
        let mut sums = [0f32; LANES];
        for chunk in self.samples.chunks(LANES) {
            let n = chunk.len();
            for (lane, pair) in chunk.iter().enumerate() {
                slots[0][lane] = pair[0];
            }
            for (i, &word) in ops.iter().enumerate() {
                let (inputs, output) = slots.split_at_mut(i + 1);
                let a = &inputs[((word >> 8) & 255) as usize];
                let b = &inputs[(word >> 16) as usize];
                // Dispatch once per instruction so the lane loop can vectorize.
                let dst = &mut output[0][..n];
                match word & 255 {
                    0 => dst.copy_from_slice(&a[..n]),
                    1 => apply(dst, a, a, |x, y| x * y),
                    2 => apply(dst, a, b, |x, _| x * 2.),
                    3 => apply(dst, a, b, |x, _| x + 1.),
                    4 => apply(dst, a, b, |x, _| x * 0.5),
                    5 => apply(dst, a, b, |x, _| -x),
                    6 => apply(dst, a, b, |x, y| x + y),
                    7 => apply(dst, a, b, |x, y| x - y),
                    8 => apply(dst, a, b, |x, y| x * y),
                    _ => unreachable!(),
                }
            }
            for (lane, pair) in chunk.iter().enumerate() {
                let diff = slots[ops.len()][lane] - pair[1];
                sums[lane] += diff * diff;
            }
        }
        let mut stride = LANES / 2;
        while stride != 0 {
            for j in 0..stride {
                sums[j] += sums[j + stride];
            }
            stride /= 2;
        }
        sums[0] / self.samples.len() as f32
    }
}

fn apply(dst: &mut [f32], a: &[f32; LANES], b: &[f32; LANES], f: impl Fn(f32, f32) -> f32) {
    for (j, out) in dst.iter_mut().enumerate() {
        *out = f(a[j], b[j]);
    }
}

fn compile(batch: &MultiObjectiveBatch<'_>) -> Result<PackedGraphs, String> {
    if batch.quality_count != 1 || batch.metric_names != ["loss", "complexity"] {
        return Err("Expected loss and complexity in that order".into());
    }
    if batch
        .requests
        .iter()
        .any(|r| r.graph.nodes.len() > MAX_NODES)
    {
        return Err("Arithmetic graphs support at most 32 nodes".into());
    }
    let mut graphs = batch.pack(|node| {
        if !node.params.is_empty() {
            return Err(format!("Unexpected parameters for {}", node.name));
        }
        OPS.iter()
            .position(|&op| op == node.name)
            .map(|i| i as u32)
            .ok_or_else(|| format!("Unsupported operation {}", node.name))
    })?;
    for (nodes, edges) in graphs
        .node_offsets
        .windows(2)
        .zip(graphs.edge_offsets.windows(2))
    {
        let program = &mut graphs.nodes[nodes[0] as usize..nodes[1] as usize];
        let links = &graphs.edges[edges[0] as usize..edges[1] as usize];
        order_instructions(program, links)?;
    }
    Ok(graphs)
}

// The packer checked edge bounds and acyclicity. Slot 0 holds the input.
// Each subsequent word stores the opcode and two earlier slots in three bytes.
fn order_instructions(ops: &mut [u32], edges: &[[u32; 2]]) -> Result<(), String> {
    let n = ops.len();
    let mut parents = [[None; 2]; MAX_NODES];
    let mut root = [true; MAX_NODES];
    for &[parent, child] in edges {
        root[parent as usize] = false;
        let row = &mut parents[child as usize];
        let slot = row
            .iter_mut()
            .find(|p| p.is_none())
            .ok_or("Too many operands")?;
        *slot = Some(parent as usize);
    }
    if root[..n].iter().filter(|&&flag| flag).count() != 1 {
        return Err("Expected one output node".into());
    }
    let mut slots = [0u32; MAX_NODES];
    let mut words = [0u32; MAX_NODES];
    for (position, word) in words[..n].iter_mut().enumerate() {
        let i = (0..n)
            .find(|&idx| slots[idx] == 0 && parents[idx].iter().flatten().all(|&p| slots[p] != 0))
            .ok_or("Cyclic expression")?;
        let [a, b] = parents[i];
        if (ops[i] >= 6) != b.is_some() {
            return Err(format!("Wrong arity for {}", OPS[ops[i] as usize]));
        }
        *word = ops[i] | (a.map_or(0, |p| slots[p]) << 8) | (b.map_or(0, |p| slots[p]) << 16);
        slots[i] = (position + 1) as u32;
    }
    ops.copy_from_slice(&words[..n]);
    Ok(())
}

#[cfg(any(target_os = "macos", test))]
fn required_bytes(graphs: usize, nodes: usize, samples: usize) -> Result<u64, String> {
    // Two header words, graph offsets including the end, one word per node,
    // a pair per sample and two output words per graph.
    let words = 3 + 3 * graphs as u128 + nodes as u128 + 2 * samples as u128;
    if words > u32::MAX as u128 {
        return Err("Batch exceeds the 32-bit Metal address range".into());
    }
    Ok(words as u64 * 4)
}
