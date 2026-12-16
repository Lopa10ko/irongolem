use std::sync::Arc;

use super::constants::MAX_GRAPH_GEN_ATTEMPTS;
use super::operators::crossover::Crossover;
use super::operators::elitism::Elitism;
use super::operators::mutation::Mutation;
use super::operators::reproduction::{EvaluationAttemptsError, ReproductionController};
use super::operators::selection::Selection;
use super::operators::PopulationT;
use super::params::{GPAlgorithmParameters, GraphGenerationParams, GraphRequirements};
use crate::golem::dag::{Graph, GraphDelegate};
use crate::golem::optimisers::evaluation::{MultiObjectiveEvaluator, ObjectiveFn};
use crate::golem::optimisers::history::Individual;
use crate::golem::optimisers::initial_population_generator::InitialPopulationGenerator;
use crate::golem::optimisers::objective::{Objective, ObjectiveEvaluate};
use crate::golem::optimisers::opt_history::OptHistory;
use crate::golem::optimisers::populational_optimizer::PopulationalOptimizer;

pub struct EvoGraphOptimizer {
    pub populational: PopulationalOptimizer,
    elitism: Elitism,
    reproducer: ReproductionController,
    initial_individuals: Vec<Individual>,
}

impl EvoGraphOptimizer {
    pub fn new(
        objective: Objective,
        initial_graphs: Option<Vec<Arc<GraphDelegate>>>,
        requirements: GraphRequirements,
        graph_generation_params: GraphGenerationParams,
        graph_optimizer_params: GPAlgorithmParameters,
    ) -> Self {
        let graph_optimizer_params =
            graph_optimizer_params.for_objective(objective.is_multi_objective());
        let mut requirements = requirements;
        if requirements.start_depth > 0 {
            requirements.max_depth = requirements.start_depth;
        }

        let initial_graphs = if initial_graphs
            .as_ref()
            .is_none_or(|graphs| graphs.is_empty())
        {
            let mut generator = InitialPopulationGenerator::new(
                graph_optimizer_params.pop_size,
                graph_generation_params.clone(),
                requirements.clone(),
            );
            Some(generator.generate())
        } else {
            initial_graphs
        };

        let selection = Selection::new(graph_optimizer_params.clone(), requirements.clone());
        let crossover = Crossover::new(
            graph_optimizer_params.clone(),
            requirements.clone(),
            graph_generation_params.clone(),
        );
        let mutation = Mutation::new(
            graph_optimizer_params.clone(),
            requirements.clone(),
            graph_generation_params.clone(),
        );
        let elitism = Elitism::new(graph_optimizer_params.clone(), requirements.clone());
        let reproducer = ReproductionController::new(
            graph_optimizer_params.clone(),
            selection,
            mutation,
            crossover,
        );

        let populational = PopulationalOptimizer::new(
            objective,
            initial_graphs,
            requirements,
            graph_generation_params,
            graph_optimizer_params,
        );
        let initial_individuals = populational
            .base
            .initial_graphs
            .clone()
            .unwrap_or_default()
            .into_iter()
            .map(Individual::new)
            .collect();

        Self {
            populational,
            elitism,
            reproducer,
            initial_individuals,
        }
    }

    pub fn history(&self) -> Option<&OptHistory> {
        self.populational.base.history.as_ref()
    }

    pub fn graph_generation_params(&self) -> &GraphGenerationParams {
        &self.populational.base.graph_generation_params
    }

    pub fn optimise(
        &mut self,
        objective_eval: &ObjectiveEvaluate,
    ) -> Result<Vec<Arc<GraphDelegate>>, EvaluationAttemptsError> {
        Ok(self
            .optimise_individuals(objective_eval)?
            .into_iter()
            .map(|ind| ind.graph)
            .collect())
    }

    /// Run once and return the evaluated archive, including scores and lineage.
    /// After either entry point, use `populational.best_individuals()` to
    /// inspect the archive again without evaluating any graphs.
    pub fn optimise_individuals(
        &mut self,
        objective_eval: &ObjectiveEvaluate,
    ) -> Result<PopulationT, EvaluationAttemptsError> {
        self.start(&objective_eval.objective)?;
        let objective = objective_eval.objective.clone();
        let objective_fn: ObjectiveFn = Arc::new(move |graph| objective.evaluate(graph));
        let evaluate = self
            .populational
            .eval_dispatcher()
            .dispatch(objective_fn, Some(self.populational.timer.clone()));
        self.run(&mut |population| Ok(evaluate(population)))
    }

    /// Run the same evolution using an explicit batch backend and its worker limits.
    pub fn optimise_batched(
        &mut self,
        evaluator: &mut MultiObjectiveEvaluator<'_>,
    ) -> Result<PopulationT, EvaluationAttemptsError> {
        self.start(evaluator.objective())?;
        let adapter = self.graph_generation_params().adapter.clone();
        let mut timer = self.populational.timer.clone();
        self.run(&mut |population| {
            evaluator
                .evaluate(population, adapter.as_ref(), &mut timer)
                .map_err(EvaluationAttemptsError::new)
        })
    }

    fn start(&mut self, objective: &Objective) -> Result<(), EvaluationAttemptsError> {
        if self.populational.population.is_some() {
            return Err(EvaluationAttemptsError::new(
                "This optimizer has already run",
            ));
        }
        if !self.populational.base.objective.same_metrics(objective) {
            return Err(EvaluationAttemptsError::new(
                "Evaluation metrics differ from the search objective",
            ));
        }
        self.populational.timer.start();
        Ok(())
    }

    fn run(
        &mut self,
        evaluator: &mut impl FnMut(PopulationT) -> Result<PopulationT, EvaluationAttemptsError>,
    ) -> Result<PopulationT, EvaluationAttemptsError> {
        let mut generation = self.initial_population(evaluator)?;
        while !self.populational.should_stop() {
            let Some(mut next) = self.evolve_population(evaluator)? else {
                break;
            };
            for individual in &mut next {
                individual.set_native_generation(generation);
            }
            self.populational.update_population(next, None, None);
            generation += 1;
        }

        let best = self.populational.best_individuals();
        self.populational
            .update_population(best.clone(), Some("final_choices"), None);

        Ok(best)
    }

    // The history index includes extension. The generation budget does not.
    fn initial_population(
        &mut self,
        evaluator: &mut impl FnMut(PopulationT) -> Result<PopulationT, EvaluationAttemptsError>,
    ) -> Result<usize, EvaluationAttemptsError> {
        let mut evaluated = evaluator(self.initial_individuals.clone())?;
        if evaluated.is_empty() && self.populational.base.objective.is_multi_objective() {
            return Err(EvaluationAttemptsError::new(
                "No valid multi-objective initial evaluations",
            ));
        }
        for individual in &mut evaluated {
            individual.set_native_generation(0);
        }
        self.populational
            .update_population(evaluated, Some("initial_assumptions"), None);

        let pop_size = self.populational.base.graph_optimizer_params.pop_size;
        if self.initial_individuals.len() < pop_size {
            if let Some(pop) = &self.populational.population {
                let mut extended = evaluator(self.extend_population(pop, pop_size))?;
                for individual in &mut extended {
                    individual.set_native_generation(1);
                }
                self.populational.record_extension(extended);
                return Ok(2);
            }
        }
        Ok(1)
    }

    fn extend_population(&self, pop: &PopulationT, target: usize) -> PopulationT {
        let verifier = self
            .populational
            .base
            .graph_generation_params
            .verifier
            .clone();
        let mut extended = pop.clone();
        let mut graph_ids: std::collections::HashSet<_> =
            pop.iter().map(|i| i.graph.descriptive_id()).collect();

        for _ in 0..MAX_GRAPH_GEN_ATTEMPTS {
            if extended.len() >= target || pop.is_empty() {
                break;
            }
            if let Some(offspring) = self.reproducer.mutation.mutate_for_extension(pop) {
                let id = offspring.graph.descriptive_id();
                if !graph_ids.contains(&id) && verifier(&offspring.graph) {
                    graph_ids.insert(id);
                    extended.push(offspring);
                }
            }
        }
        extended
    }

    fn evolve_population(
        &self,
        evaluator: &mut impl FnMut(PopulationT) -> Result<PopulationT, EvaluationAttemptsError>,
    ) -> Result<Option<PopulationT>, EvaluationAttemptsError> {
        let parents = self.populational.population.as_deref().unwrap_or_default();
        let Some(offspring) = self.reproducer.try_reproduce(parents.to_vec(), evaluator)? else {
            return Ok(None);
        };
        let params = &self.reproducer.parameters;
        let new_population = profile_step!(
            survival_ns,
            params.inheritance.select(
                parents,
                offspring,
                params.pop_size,
                &self.reproducer.selection,
            )
        );
        if params.multi_objective {
            return Ok(Some(new_population));
        }
        let best = self.populational.best_individuals();
        Ok(Some(self.elitism.call(best, new_population)))
    }
}
