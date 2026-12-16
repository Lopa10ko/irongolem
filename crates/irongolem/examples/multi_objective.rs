//! Evolve chains that approximate 2x² + 1 and inspect the error–size trade-off.
//! Pass --batched to replay five restarts with a shared evaluation cache.

#[path = "common/arithmetic.rs"]
mod arithmetic;
use arithmetic::{operations, optimizer};
use irongolem::golem::optimisers::{
    MultiObjectiveCache, MultiObjectiveEvaluator, Objective, ObjectiveEvaluate, PopulationT,
};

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
    let objective = arithmetic::objective();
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
