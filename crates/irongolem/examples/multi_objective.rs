//! Evolve chains that approximate 2x² + 1 and inspect the error–size trade-off.
//! Pass --batched to replay five restarts with a shared evaluation cache.

use std::collections::HashMap;
use std::sync::Arc;

use irongolem::golem::optimisers::{
    EvoGraphOptimizer, GPAlgorithmParameters, GraphGenerationParams, GraphRequirements,
    Inheritance, MultiObjectiveCache, MultiObjectiveEvaluator, MutationTypesEnum, Objective,
    ObjectiveEvaluate, PopulationT,
};
use irongolem::{Graph, GraphDelegate, LinkedGraphNode};

fn chain(names: &[&str]) -> Arc<GraphDelegate> {
    let mut node = LinkedGraphNode::from_name(names[0]);
    for name in &names[1..] {
        node = LinkedGraphNode::with_parents(*name, vec![node]);
    }
    Arc::new(GraphDelegate::new(node))
}

fn operations(graph: &GraphDelegate) -> Vec<String> {
    // These chains are stored from the output node back to the input.
    graph
        .nodes()
        .iter()
        .rev()
        .map(|n| n.read().unwrap().content.name.clone())
        .collect()
}

fn loss(graph: Arc<GraphDelegate>) -> Result<f64, &'static str> {
    let operations = operations(&graph);
    let mut error = 0.0;
    for x in [-2.0_f64, -1.0, 0.0, 1.0, 2.0] {
        let mut y = x;
        for operation in &operations {
            y = match operation.as_str() {
                "square" => y * y,
                "double" => 2.0 * y,
                "increment" => y + 1.0,
                _ => return Err("unknown operation"),
            };
        }
        error += (y - (2.0 * x * x + 1.0)).powi(2);
    }
    Ok(error / 5.0)
}

fn optimizer(objective: &Objective) -> EvoGraphOptimizer {
    let initial = vec![
        chain(&["square"]),
        chain(&["double"]),
        chain(&["square", "double"]),
        chain(&["increment", "square"]),
        chain(&["square", "double", "double"]),
        chain(&["square", "square", "increment"]),
    ];
    let params = GPAlgorithmParameters::new(initial.len())
        .with_inheritance(Inheritance::SteadyState)
        .with_mutation_types(vec![MutationTypesEnum::SingleChange])
        .with_mutation_prob(1.0)
        .with_crossover_prob(0.0)
        .with_random_seed(42);
    let requirements = GraphRequirements {
        num_of_generations: Some(6),
        n_jobs: 2,
        ..GraphRequirements::default()
    };
    let operators =
        GraphGenerationParams::new(["square", "double", "increment"].map(String::from).to_vec());
    EvoGraphOptimizer::new(
        objective.clone(),
        Some(initial),
        requirements,
        operators,
        params,
    )
}

fn replay(objective: &Objective) -> Result<PopulationT, Box<dyn std::error::Error>> {
    let scope = ("2x² + 1", -2..=2, "f64");
    let mut cache = MultiObjectiveCache::new(scope.clone(), objective)?;
    let mut front = Vec::new();
    for restart in 1..=5 {
        let mut evaluator = MultiObjectiveEvaluator::cpu(objective, 2, 4)?
            .with_cache(&mut cache, &scope, restart)?;
        front = optimizer(objective).optimise_batched(&mut evaluator)?;
        eprintln!("Restart {restart}  {:?}", evaluator.counts());
    }
    Ok(front)
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let objective = Objective::multi_objective(
        HashMap::from([("loss".into(), "mean squared error".into())]),
        HashMap::from([("complexity".into(), "node count".into())]),
    )
    .with_fallible_evaluator("loss", loss)
    .with_evaluator("complexity", Arc::new(|graph| graph.length() as f64));
    let front = if std::env::args().any(|arg| arg == "--batched") {
        replay(&objective)?
    } else {
        optimizer(&objective).optimise_individuals(&ObjectiveEvaluate::new(objective))?
    };
    // The archive distinguishes generations. Display each chain only once.
    let mut displayed = std::collections::HashSet::new();
    println!("   MSE   nodes   operations");
    for individual in front {
        let chain = operations(&individual.graph).join(" → ");
        if !displayed.insert(chain.clone()) {
            continue;
        }
        let scores = individual.fitness.values();
        println!("{:6.2}   {:5}   {}", scores[0], scores[1], chain);
    }
    Ok(())
}
