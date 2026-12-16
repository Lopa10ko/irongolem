use irongolem::golem::dag::ConvertedGraph;
use irongolem::golem::optimisers::{
    metal::RegressionData, EvoGraphOptimizer, GPAlgorithmParameters, GraphGenerationParams,
    GraphRequirements, Inheritance, MutationTypesEnum, Objective, OptNodeFactory, PopulationT,
};
use irongolem::{GraphDelegate, LinkedGraphNode};
use serde_json::{json, Value};
use std::collections::{hash_map::DefaultHasher, HashMap};
use std::hash::{Hash, Hasher};
use std::sync::Arc;

const UNARY: [&str; 3] = ["identity", "increment", "negate"];
const BINARY: [&str; 2] = ["add", "subtract"];
pub const SAMPLES: usize = 16_384;
pub const STEPS: usize = 6;

pub fn dataset() -> Result<RegressionData, String> {
    RegressionData::new(
        (0..SAMPLES)
            .map(|i| {
                let x = (i % 5) as f32 - 2.;
                [x, 2. * x * x + 1.]
            })
            .collect(),
    )
}

pub fn objective() -> Objective {
    Objective::multi_objective(
        HashMap::from([("loss".to_string(), "mean squared error".into())]),
        HashMap::from([("complexity".to_string(), "node count".into())]),
    )
}

// Enumerate distinct operation strings in a seeded permutation. 104729 is
// coprime to 2 * 3^(n-1), the number of strings for each fork size.
fn graph(index: usize, length: usize, seed: u64) -> Arc<GraphDelegate> {
    let n = length + index % 3;
    let mut code =
        (index / 3 * 104729 + (seed as usize + 1) * 1_000_003) % (2 * 3usize.pow(n as u32 - 1));
    let merge = BINARY[code % 2];
    code /= 2;
    let mut unary = || {
        let op = UNARY[code % 3];
        code /= 3;
        op
    };
    let root = LinkedGraphNode::from_name(unary());
    let mut left = root.clone();
    let mut right = root;
    let arm = (n - 2) / 3;
    for _ in 0..arm {
        left = LinkedGraphNode::with_parents(unary(), vec![left]);
        right = LinkedGraphNode::with_parents(unary(), vec![right]);
    }
    let mut output = LinkedGraphNode::with_parents(merge, vec![left, right]);
    for _ in 0..n - 2 - 2 * arm {
        output = LinkedGraphNode::with_parents(unary(), vec![output]);
    }
    Arc::new(GraphDelegate::new(output))
}

#[derive(Clone, Copy)]
pub struct Case {
    pub population: usize,
    pub length: usize,
    pub seed: u64,
}

impl Case {
    pub fn optimizer(self, objective: &Objective, steps: usize) -> EvoGraphOptimizer {
        let initial = (0..self.population)
            .map(|i| graph(i, self.length, self.seed))
            .collect();
        let unary = UNARY.map(String::from).to_vec();
        let binary = BINARY.map(String::from).to_vec();
        let mut generation = GraphGenerationParams::new([unary.clone(), binary.clone()].concat());
        generation.node_factory =
            Arc::new(OptNodeFactory::from_operation_groups(vec![unary, binary]));
        let params = GPAlgorithmParameters::new(self.population)
            .with_inheritance(Inheritance::SteadyState)
            .with_mutation_types(vec![MutationTypesEnum::SingleChange])
            .with_mutation_prob(1.)
            .with_crossover_prob(0.)
            .with_random_seed(self.seed);
        let requirements = GraphRequirements {
            num_of_generations: Some(steps),
            keep_n_best: 3,
            max_depth: 18,
            start_depth: 18,
            timeout: None,
            early_stopping_timeout: None,
            ..Default::default()
        };
        EvoGraphOptimizer::new(
            objective.clone(),
            Some(initial),
            requirements,
            generation,
            params,
        )
    }
}

// Compare stable evaluation IDs, ordered graph edges, scores and immediate
// parent IDs. Random UIDs are used only to look up corresponding archive rows.
pub fn signature(
    opt: &EvoGraphOptimizer,
    front: &PopulationT,
    case: Case,
) -> Result<Value, String> {
    let history = opt.history().ok_or("Missing history")?;
    if history.generations.len() != STEPS + 2
        || history.archive_history.len() != STEPS + 2
        || front.is_empty()
    {
        return Err("Incomplete history or archive".into());
    }
    let mut ids = HashMap::new();
    let mut hash = DefaultHasher::new();
    let mut best = Vec::new();
    let mut sizes = Vec::new();
    for (generation, archive) in history.generations.iter().zip(&history.archive_history) {
        let mut loss = f64::INFINITY;
        let mut nodes = 0;
        for ind in &generation.individuals {
            let id = ind.metadata["evaluation_id"]
                .as_u64()
                .ok_or("Missing evaluation ID")?;
            ids.insert(ind.uid.as_str(), id);
            id.hash(&mut hash);
            let graph = ConvertedGraph::from_graph(ind.graph.as_ref())?;
            graph.hash(&mut hash);
            let scores = ind.fitness.values();
            if scores.len() != 2
                || !scores[0].is_finite()
                || scores[1] != graph.nodes.len() as f64
                || !(case.length..=case.length + 2).contains(&graph.nodes.len())
            {
                return Err("Invalid score or graph length".into());
            }
            scores[0].to_bits().hash(&mut hash);
            ind.native_generation.hash(&mut hash);
            if let Some(op) = &ind.parent_operator {
                op.operators.hash(&mut hash);
                for parent in op.parents() {
                    parent.metadata["evaluation_id"]
                        .as_u64()
                        .ok_or("Missing parent ID")?
                        .hash(&mut hash);
                }
            }
            loss = loss.min(scores[0]);
            nodes += graph.nodes.len();
        }
        if generation.generation_num <= STEPS && generation.len() != case.population {
            return Err("Unexpected population size".into());
        }
        for uid in archive {
            ids.get(uid.as_str())
                .ok_or("Unresolved archive UID")?
                .hash(&mut hash);
        }
        sizes.push(nodes);
        best.push(loss);
    }
    let choices: Vec<_> = front.iter().map(|i| i.fitness.values()).collect();
    if history
        .archive_history
        .last()
        .unwrap()
        .iter()
        .ne(front.iter().map(|i| &i.uid))
    {
        return Err("Final choices differ from archive".into());
    }
    Ok(
        json!({"history":format!("{:016x}",hash.finish()),"best_loss":best,"nodes":sizes,"front":choices}),
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashSet;
    #[test]
    fn branching_graphs_are_distinct_and_in_range() {
        for length in [6, 16] {
            let mut keys = HashSet::new();
            for i in 0..512 {
                let g = ConvertedGraph::from_graph(graph(i, length, 1).as_ref()).unwrap();
                assert_eq!(g.nodes.len(), length + i % 3);
                assert_eq!(g.edges.len(), g.nodes.len());
                assert!(keys.insert(g));
            }
        }
    }
}
