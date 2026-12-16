use std::collections::HashSet;
use std::sync::Arc;

use super::operators::EvaluationOperator;
use super::operators::PopulationT;
use crate::golem::dag::Graph;
use crate::golem::optimisers::genetic::constants::MIN_POP_SIZE;
use crate::golem::optimisers::genetic::rng::GeneticRng;
use crate::golem::optimisers::history::Individual;

/// Increases structural uniqueness of `population`, refilling to [`MIN_POP_SIZE`] when needed.
pub fn get_structure_unique_population(
    population: PopulationT,
    evaluator: EvaluationOperator,
    rng: &GeneticRng,
) -> PopulationT {
    let mut seen = HashSet::new();
    let mut unique_population: PopulationT = population
        .into_iter()
        .filter(|ind| seen.insert(ind.graph.descriptive_id()))
        .collect();

    if unique_population.len() < MIN_POP_SIZE {
        unique_population = extend_population(unique_population, MIN_POP_SIZE, rng);
    }

    evaluator(unique_population)
}

fn extend_population(
    mut pop: PopulationT,
    target_pop_size: usize,
    rng: &GeneticRng,
) -> PopulationT {
    if pop.is_empty() {
        return pop;
    }
    let original_len = pop.len();
    for _ in original_len..target_pop_size {
        let idx = rng.gen_range(0..original_len);
        let graph = pop[idx].graph.deep_clone();
        pop.push(Individual::new(Arc::new(graph)));
    }
    pop
}
