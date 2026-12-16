//! Evolve a two-node graph using only the Rust library.

use std::collections::HashMap;
use std::sync::Arc;

use irongolem::golem::optimisers::{
    EvaluationAttemptsError, EvoGraphOptimizer, GPAlgorithmParameters, GraphGenerationParams,
    GraphRequirements, Inheritance, MutationTypesEnum, Objective, ObjectiveEvaluate,
};
use irongolem::{Graph, GraphDelegate, LinkedGraphNode};

fn main() -> Result<(), EvaluationAttemptsError> {
    let source = LinkedGraphNode::from_name("a");
    let start = GraphDelegate::new(LinkedGraphNode::with_parents("a", vec![source]));
    let objective = Objective::new(HashMap::from([("mismatches".into(), "mismatches".into())]))
        .with_evaluator(
            "mismatches",
            Arc::new(|graph| {
                graph
                    .nodes()
                    .iter()
                    .filter(|node| node.read().unwrap().content.name != "b")
                    .count() as f64
            }),
        );

    let requirements = GraphRequirements {
        num_of_generations: Some(3),
        n_jobs: 2,
        ..GraphRequirements::default()
    };
    let operators =
        GraphGenerationParams::new(["a", "b", "c", "d", "e"].map(String::from).to_vec());
    let parameters = GPAlgorithmParameters::new(5)
        .with_random_seed(42)
        .with_inheritance(Inheritance::SteadyState)
        .with_mutation_types(vec![MutationTypesEnum::SingleChange])
        .with_mutation_prob(1.0)
        .with_crossover_prob(0.0);
    let mut optimizer = EvoGraphOptimizer::new(
        objective.clone(),
        Some(vec![Arc::new(start)]),
        requirements,
        operators,
        parameters,
    );
    let best = optimizer.optimise(&ObjectiveEvaluate::new(objective))?;
    for generation in &optimizer.history().unwrap().generations {
        let label = generation.label.as_deref().unwrap_or("evolution");
        println!("{label}  population size {}", generation.len());
    }
    for graph in best {
        println!("Best graph  {}", graph.descriptive_id());
    }
    Ok(())
}
