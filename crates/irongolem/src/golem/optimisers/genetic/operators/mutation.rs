use std::sync::Arc;

use super::base_mutations::{choose_exchange, insert_into_dag, mutation_fn, MutationTypesEnum};
use super::operator::{OperatorBase, PopulationT};
use crate::golem::dag::{same_candidate, GraphDelegate, IndexBuffers, IndexedDag};
use crate::golem::optimisers::genetic::params::{
    GPAlgorithmParameters, GraphGenerationParams, DEFAULT_VERIFIER,
};
use crate::golem::optimisers::genetic::GraphRequirements;
use crate::golem::optimisers::history::Individual;

#[derive(Debug, Clone)]
pub struct Mutation {
    base: OperatorBase,
    graph_generation_params: GraphGenerationParams,
}

impl Mutation {
    pub fn new(
        parameters: GPAlgorithmParameters,
        requirements: GraphRequirements,
        graph_gen_params: GraphGenerationParams,
    ) -> Self {
        Self {
            base: OperatorBase::new(parameters, requirements),
            graph_generation_params: graph_gen_params,
        }
    }

    /// Apply mutation to a single individual or a population.
    pub fn call(&self, target: MutationTarget) -> MutationResult {
        match target {
            MutationTarget::Individual(individual) => {
                MutationResult::Individual(self.mutate_individual(
                    individual,
                    self.base.parameters.mutation_prob,
                    &mut IndexBuffers::default(),
                ))
            }
            MutationTarget::Population(population) => {
                MutationResult::Population(self.mutate_population(population))
            }
        }
    }

    /// Convenience wrapper used by reproduction controller.
    pub fn call_population(&self, population: PopulationT) -> PopulationT {
        self.mutate_population(population)
    }

    fn mutate_population(&self, population: PopulationT) -> PopulationT {
        let mut buffers = IndexBuffers::default();
        population
            .into_iter()
            .filter_map(|ind| {
                self.mutate_individual(ind, self.base.parameters.mutation_prob, &mut buffers)
            })
            .collect()
    }

    pub(crate) fn mutate_for_extension(&self, parents: &[Individual]) -> Option<Individual> {
        self.mutate_individual(
            self.base.rng.random_choice(parents)?,
            1.0,
            &mut IndexBuffers::default(),
        )
    }

    fn indexed_change(
        &self,
        parent: &GraphDelegate,
        buffers: &mut IndexBuffers,
    ) -> Option<GraphDelegate> {
        let dag = profile_step!(clone_ns, IndexedDag::read(parent.operator(), buffers))?;
        let exchange = profile_step!(
            change_ns,
            choose_exchange(
                dag.nodes(),
                &self.graph_generation_params.node_factory,
                &self.base.rng,
                dag.choices
            )
        );
        // A custom verifier may edit even a candidate with no exchange.
        let mut candidate = GraphDelegate::empty();
        *candidate.operator_mut() = profile_step!(clone_ns, dag.materialize(exchange));
        Some(candidate)
    }

    fn structural_copy(
        &self,
        parent: &GraphDelegate,
        kind: MutationTypesEnum,
        buffers: &mut IndexBuffers,
    ) -> Option<GraphDelegate> {
        use MutationTypesEnum::{SingleAdd, SingleDrop, SingleEdge};
        if !matches!(kind, SingleAdd | SingleEdge | SingleDrop) {
            return None;
        }
        let dag = IndexedDag::read(parent.operator(), buffers)?;
        // Anonymous nodes use fresh UIDs in equality checks on insertion.
        if kind == SingleAdd
            && dag
                .nodes()
                .iter()
                .any(|n| n.read().unwrap().content.name.is_empty())
        {
            return None;
        }
        let mut copy = GraphDelegate::empty();
        *copy.operator_mut() = dag.materialize(None);
        Some(copy)
    }

    fn mutate_individual(
        &self,
        individual: Individual,
        probability: f64,
        buffers: &mut IndexBuffers,
    ) -> Option<Individual> {
        let rng = &self.base.rng;
        let mutation_type = rng
            .random_choice(&self.base.parameters.mutation_types)
            .unwrap_or(MutationTypesEnum::SingleChange);
        if rng.gen_f64() >= probability || mutation_type == MutationTypesEnum::None {
            return Some(individual);
        }

        let mutation_func = mutation_fn(mutation_type);
        for _ in 0..self.base.parameters.max_num_of_operator_attempts {
            let indexed = if mutation_type == MutationTypesEnum::SingleChange {
                self.indexed_change(&individual.graph, buffers)
            } else {
                None
            };
            let verifier = &self.graph_generation_params.verifier;
            // Only a single exchange leaves the validated indexed topology intact.
            let verified = indexed.is_some() && Arc::ptr_eq(verifier, &DEFAULT_VERIFIER);
            let new_graph = indexed.unwrap_or_else(|| {
                let (copy, named_dag) = profile_step!(
                    clone_ns,
                    match self.structural_copy(&individual.graph, mutation_type, buffers) {
                        Some(copy) => (copy, true),
                        None => (individual.graph.deep_clone(), false),
                    }
                );
                profile_step!(
                    change_ns,
                    if named_dag && mutation_type == MutationTypesEnum::SingleAdd {
                        insert_into_dag(
                            copy,
                            &self.base.requirements,
                            &self.graph_generation_params.node_factory,
                            rng,
                        )
                    } else {
                        mutation_func(
                            copy,
                            &self.base.requirements,
                            &self.graph_generation_params,
                            &self.base.parameters,
                            rng,
                        )
                    }
                )
            });

            if !verified && !profile_step!(verify_ns, verifier(&new_graph)) {
                continue;
            }
            if profile_step!(equality_ns, same_candidate(&new_graph, &individual.graph)) {
                return None;
            }
            let op = crate::golem::optimisers::history::ParentOperator::new(
                "mutation",
                format!("{mutation_type:?}"),
                vec![Arc::new(individual)],
            );
            return Some(Individual::new(Arc::new(new_graph)).with_parent_operator(op));
        }
        None
    }
}

#[allow(clippy::large_enum_variant)]
pub enum MutationTarget {
    Individual(Individual),
    Population(PopulationT),
}

#[allow(clippy::large_enum_variant)]
pub enum MutationResult {
    Individual(Option<Individual>),
    Population(PopulationT),
}
