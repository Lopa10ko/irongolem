use std::cmp::Ordering;

use super::operators::base_mutations::change_node_operation;
use super::operators::selection::tournament_winner;
use super::params::OptNodeFactory;
use super::rng::GeneticRng;
use crate::golem::dag::ConvertedGraph;

#[derive(Debug)]
pub struct SearchConfig {
    pub seed: u64,
    pub max_generations: usize,
    pub max_evaluations: usize,
    pub operations: Vec<String>,
}

#[derive(Debug, Clone)]
pub struct EvaluationRequest {
    pub id: usize,
    pub graph: ConvertedGraph,
}

#[derive(Debug)]
pub struct EvaluationResult {
    pub id: usize,
    pub fitness: Result<f64, String>,
}

pub struct EvaluationLineage {
    pub parent_id: Option<usize>,
    pub edit: Option<String>,
}

#[derive(Default)]
pub struct BatchEvaluation {
    pub results: Vec<EvaluationResult>,
    pub interruption: Option<String>,
}

impl From<Result<Vec<EvaluationResult>, String>> for BatchEvaluation {
    fn from(result: Result<Vec<EvaluationResult>, String>) -> Self {
        match result {
            Ok(results) => Self {
                results,
                interruption: None,
            },
            Err(error) => Self {
                results: Vec::new(),
                interruption: Some(error),
            },
        }
    }
}

#[derive(Debug, PartialEq)]
pub struct EvaluationObservation {
    pub id: usize,
    pub parent_id: Option<usize>,
    pub edit: Option<String>,
    pub generation: usize,
    pub graph: ConvertedGraph,
    pub fitness: Result<f64, String>,
}

pub struct MutationProposal {
    pub graph: ConvertedGraph,
    pub edit: Option<String>,
}

/// One graph in an ordered, canonically indexed search space.
pub struct IndexedGraph<'a> {
    pub graph: &'a ConvertedGraph,
    pub edits: Vec<(&'a str, Vec<usize>)>,
}

#[derive(Debug, Default, PartialEq, Eq)]
pub struct EvaluationCounts {
    pub attempted: usize,
    pub successful: usize,
    pub failed: usize,
    pub reused: usize,
}

#[derive(Debug, PartialEq, Eq)]
pub enum GraphSource {
    Initial(usize),
    Offspring(usize),
}

#[derive(Debug, PartialEq, Eq)]
pub struct GraphRejection {
    pub generation: usize,
    pub source: GraphSource,
    pub reason: String,
}

#[derive(Debug, Default, PartialEq, Eq)]
pub enum StopReason {
    #[default]
    NoValidInitialGraph,
    EvaluationLimit,
    NoScoredParents,
    GenerationLimit,
    NoValidOffspring,
    EvaluatorInterrupted,
}

#[derive(Debug, Default, PartialEq)]
pub struct RunReport {
    pub counts: EvaluationCounts,
    pub evolution_steps: usize,
    pub stop_reason: StopReason,
    pub interruption: Option<String>,
    pub evaluations: Vec<EvaluationObservation>,
    /// Each recorded population lists individual IDs in fitness order.
    pub generations: Vec<Vec<usize>>,
    pub rejected_graphs: Vec<GraphRejection>,
    pub unknown_result_ids: Vec<usize>,
    /// Cumulative submitted-destination inspections excluded at each generation.
    pub filtered_edits: Vec<usize>,
}

impl RunReport {
    pub fn best(&self) -> Option<&EvaluationObservation> {
        let id = self.generations.last()?.first()?;
        self.evaluations.get(*id)
    }

    fn compare_fitness(&self, left: usize, right: usize) -> Ordering {
        let left_score = self.evaluations[left]
            .fitness
            .as_ref()
            .expect("A ranked individual has a score");
        let right_score = self.evaluations[right]
            .fitness
            .as_ref()
            .expect("A ranked individual has a score");
        left_score
            .partial_cmp(right_score)
            .expect("Ranked scores are finite")
            .then(left.cmp(&right))
    }

    fn reject_graph(&mut self, source: GraphSource, reason: String) {
        self.rejected_graphs.push(GraphRejection {
            generation: self.evolution_steps,
            source,
            reason,
        });
    }

    fn evaluate(
        &mut self,
        graphs: Vec<(MutationProposal, Option<usize>)>,
        evaluate: &mut impl FnMut(&[EvaluationRequest], &[EvaluationLineage], usize) -> BatchEvaluation,
    ) -> Vec<usize> {
        if graphs.is_empty() {
            return Vec::new();
        }

        let first_id = self.counts.attempted;
        let (requests, parents): (Vec<_>, Vec<_>) = graphs
            .into_iter()
            .enumerate()
            .map(|(index, (graph, parent))| {
                (
                    EvaluationRequest {
                        id: first_id + index,
                        graph: graph.graph,
                    },
                    EvaluationLineage {
                        parent_id: parent,
                        edit: graph.edit,
                    },
                )
            })
            .unzip();
        self.counts.attempted += requests.len();

        let BatchEvaluation {
            results,
            interruption,
        } = evaluate(&requests, &parents, self.evolution_steps);
        self.interruption = interruption;
        let mut outcomes = vec![None; requests.len()];
        for result in results {
            let Some(outcome) = result
                .id
                .checked_sub(first_id)
                .and_then(|index| outcomes.get_mut(index))
            else {
                self.unknown_result_ids.push(result.id);
                continue;
            };
            *outcome = Some(if outcome.is_some() {
                Err("Received duplicate evaluation results".into())
            } else {
                match result.fitness {
                    Ok(score) if !score.is_finite() => Err("Fitness must be finite".into()),
                    fitness => fitness,
                }
            });
        }

        let mut successful = Vec::new();
        for ((request, EvaluationLineage { parent_id, edit }), outcome) in
            requests.into_iter().zip(parents).zip(outcomes)
        {
            let fitness = outcome.unwrap_or_else(|| {
                Err(self
                    .interruption
                    .clone()
                    .unwrap_or_else(|| "Received a missing evaluation result".into()))
            });
            if fitness.is_ok() {
                self.counts.successful += 1;
                successful.push(request.id);
            } else {
                self.counts.failed += 1;
            }
            self.evaluations.push(EvaluationObservation {
                id: request.id,
                parent_id,
                edit,
                generation: self.evolution_steps,
                graph: request.graph,
                fitness,
            });
        }
        successful
    }
}

/// Applies a single objective to a batch in submission order.
pub fn evaluate_sequential(
    batch: &[EvaluationRequest],
    mut objective: impl FnMut(&ConvertedGraph) -> Result<f64, String>,
) -> Vec<EvaluationResult> {
    batch
        .iter()
        .map(|request| EvaluationResult {
            id: request.id,
            fitness: objective(&request.graph),
        })
        .collect()
}

fn verify_graph(
    graph: &ConvertedGraph,
    verify: &impl Fn(&ConvertedGraph) -> bool,
) -> Result<(), String> {
    graph.validate_dag()?;
    if !verify(graph) {
        return Err("Graph failed the caller's verification rule".into());
    }
    Ok(())
}

/// Runs a seeded single-objective search with a fixed attempt and generation budget.
pub fn optimise_bounded(
    initial_graphs: &[ConvertedGraph],
    config: &SearchConfig,
    verify: impl Fn(&ConvertedGraph) -> bool,
    mut evaluate: impl FnMut(&[EvaluationRequest]) -> Vec<EvaluationResult>,
) -> RunReport {
    let factory = OptNodeFactory::new(config.operations.clone());
    optimise_bounded_with(initial_graphs, config, &factory, verify, |batch| {
        Ok(evaluate(batch))
    })
}

/// Runs bounded search with a caller-provided factory and a fallible batch evaluator.
pub fn optimise_bounded_with(
    initial_graphs: &[ConvertedGraph],
    config: &SearchConfig,
    factory: &OptNodeFactory,
    verify: impl Fn(&ConvertedGraph) -> bool,
    evaluate: impl FnMut(&[EvaluationRequest]) -> Result<Vec<EvaluationResult>, String>,
) -> RunReport {
    optimise_bounded_with_mutation(
        initial_graphs,
        config,
        verify,
        |parent, rng| {
            let mut graph = parent.to_dag()?;
            if !change_node_operation(&mut graph, factory, rng) {
                return Ok(None);
            }
            Ok(Some(MutationProposal {
                graph: ConvertedGraph::from_graph(&graph)?,
                edit: None,
            }))
        },
        evaluate,
    )
}

/// Runs the same bounded search with the caller's mutation and optional edit label.
pub fn optimise_bounded_with_mutation(
    initial_graphs: &[ConvertedGraph],
    config: &SearchConfig,
    verify: impl Fn(&ConvertedGraph) -> bool,
    mut mutate: impl FnMut(&ConvertedGraph, &GeneticRng) -> Result<Option<MutationProposal>, String>,
    mut evaluate: impl FnMut(&[EvaluationRequest]) -> Result<Vec<EvaluationResult>, String>,
) -> RunReport {
    let mut report = RunReport::default();
    let capacity = initial_graphs.len();
    let mut initial = Vec::new();
    for (index, graph) in initial_graphs.iter().enumerate() {
        match verify_graph(graph, &verify) {
            Ok(()) if initial.len() < config.max_evaluations => initial.push((
                MutationProposal {
                    graph: graph.clone(),
                    edit: None,
                },
                None,
            )),
            Ok(()) => {}
            Err(reason) => report.reject_graph(GraphSource::Initial(index), reason),
        }
    }
    if report.rejected_graphs.len() == capacity {
        return report;
    }

    evolve_bounded(
        report,
        initial,
        capacity,
        config,
        |requests, _, _| evaluate(requests).into(),
        |_| Ok(()),
        |report, population, limit, rng| {
            let mut offspring = Vec::new();
            for _ in 0..capacity {
                if offspring.len() == limit {
                    break;
                }
                let parent_id =
                    tournament_winner(population, population.len(), rng, |&left, &right| {
                        report.compare_fitness(right, left)
                    })
                    .expect("A tournament has a scored parent population");
                let parent = &report.evaluations[parent_id].graph;
                match mutate(parent, rng).and_then(|proposal| {
                    if let Some(proposal) = &proposal {
                        verify_graph(&proposal.graph, &verify)?;
                    }
                    Ok(proposal)
                }) {
                    Ok(Some(proposal)) => offspring.push((proposal, Some(parent_id))),
                    Ok(None) => {}
                    Err(reason) => report.reject_graph(GraphSource::Offspring(parent_id), reason),
                }
            }
            offspring
        },
    )
}

/// Search a finite space with at most one dispatch per canonical graph index.
/// The caller supplies one index per canonical graph and stable starter and edit order.
pub fn optimise_bounded_distinct(
    space: &[IndexedGraph<'_>],
    starters: &[usize],
    config: &SearchConfig,
    verify: impl Fn(&ConvertedGraph) -> bool,
    mut evaluate: impl FnMut(&[EvaluationRequest]) -> Result<Vec<EvaluationResult>, String>,
) -> Result<RunReport, String> {
    optimise_bounded_distinct_observed(
        space,
        starters,
        config,
        verify,
        |requests, _, _| evaluate(requests).into(),
        |_| Ok(()),
    )
}

/// Runs the same distinct search, exposing lineage at evaluation and reuse at inheritance.
/// A batch may return completed results alongside an interruption to preserve a partial batch.
pub fn optimise_bounded_distinct_observed(
    space: &[IndexedGraph<'_>],
    starters: &[usize],
    config: &SearchConfig,
    verify: impl Fn(&ConvertedGraph) -> bool,
    evaluate: impl FnMut(&[EvaluationRequest], &[EvaluationLineage], usize) -> BatchEvaluation,
    record_reuse: impl FnMut(usize) -> Result<(), String>,
) -> Result<RunReport, String> {
    if starters.iter().any(|&id| id >= space.len())
        || space
            .iter()
            .flat_map(|graph| &graph.edits)
            .flat_map(|(_, destinations)| destinations)
            .any(|&id| id >= space.len())
    {
        return Err("An indexed graph is outside the search space".into());
    }
    let mut starter_indices = starters.to_vec();
    starter_indices.sort_unstable();
    if starter_indices.windows(2).any(|pair| pair[0] == pair[1]) {
        return Err("The initial population repeats a graph index".into());
    }

    let mut report = RunReport::default();
    let mut initial = Vec::new();
    let mut submitted = vec![false; space.len()];
    let mut rejected = vec![false; space.len()];
    let mut graph_indices = Vec::new();
    for (index, &id) in starters.iter().enumerate() {
        if let Err(reason) = verify_graph(space[id].graph, &verify) {
            rejected[id] = true;
            report.reject_graph(GraphSource::Initial(index), reason);
        } else if initial.len() < config.max_evaluations {
            submitted[id] = true;
            graph_indices.push(id);
            initial.push((
                MutationProposal {
                    graph: space[id].graph.clone(),
                    edit: None,
                },
                None,
            ));
        }
    }
    report.filtered_edits.push(0);
    if starters.is_empty() || report.rejected_graphs.len() == starters.len() {
        return Ok(report);
    }
    let mut filtered_edits = 0;
    Ok(evolve_bounded(
        report,
        initial,
        starters.len(),
        config,
        evaluate,
        record_reuse,
        |report, population, limit, rng| {
            let mut offspring = Vec::new();
            while offspring.len() < limit {
                let mut available = |&destination: &usize| {
                    if submitted[destination] {
                        filtered_edits += 1;
                    }
                    !submitted[destination] && !rejected[destination]
                };
                let mut has_edit = |&individual: &usize| {
                    space[graph_indices[individual]]
                        .edits
                        .iter()
                        .any(|(_, destinations)| destinations.iter().any(&mut available))
                };
                let mut parents: Vec<_> =
                    population.iter().copied().filter(&mut has_edit).collect();
                if parents.is_empty() {
                    parents.extend(
                        report
                            .evaluations
                            .iter()
                            .filter(|row| row.fitness.is_ok() && !population.contains(&row.id))
                            .map(|row| row.id)
                            .filter(has_edit),
                    );
                }
                let Some(parent) =
                    tournament_winner(&parents, parents.len(), rng, |&left, &right| {
                        report.compare_fitness(right, left)
                    })
                else {
                    break;
                };
                let families: Vec<_> = space[graph_indices[parent]]
                    .edits
                    .iter()
                    .filter_map(|(name, destinations)| {
                        let eligible: Vec<_> = destinations
                            .iter()
                            .copied()
                            .filter(&mut available)
                            .collect();
                        (!eligible.is_empty()).then_some((*name, eligible))
                    })
                    .collect();
                let (name, destinations) = &families[rng.random_index(families.len())];
                let id = destinations[rng.random_index(destinations.len())];
                match verify_graph(space[id].graph, &verify) {
                    Ok(()) => {
                        submitted[id] = true;
                        graph_indices.push(id);
                        offspring.push((
                            MutationProposal {
                                graph: space[id].graph.clone(),
                                edit: Some((*name).into()),
                            },
                            Some(parent),
                        ));
                    }
                    Err(reason) => {
                        rejected[id] = true;
                        report.reject_graph(GraphSource::Offspring(parent), reason);
                    }
                }
            }
            report.filtered_edits.push(filtered_edits);
            offspring
        },
    ))
}

fn evolve_bounded(
    mut report: RunReport,
    initial: Vec<(MutationProposal, Option<usize>)>,
    capacity: usize,
    config: &SearchConfig,
    mut evaluate: impl FnMut(&[EvaluationRequest], &[EvaluationLineage], usize) -> BatchEvaluation,
    mut record_reuse: impl FnMut(usize) -> Result<(), String>,
    mut reproduce: impl FnMut(
        &mut RunReport,
        &[usize],
        usize,
        &GeneticRng,
    ) -> Vec<(MutationProposal, Option<usize>)>,
) -> RunReport {
    let mut population = report.evaluate(initial, &mut evaluate);
    population.sort_unstable_by(|&left, &right| report.compare_fitness(left, right));
    report.generations.push(population.clone());
    let rng = GeneticRng::seeded(config.seed);
    report.stop_reason = loop {
        if report.interruption.is_some() {
            break StopReason::EvaluatorInterrupted;
        }
        let remaining = config.max_evaluations - report.counts.attempted;
        if remaining == 0 {
            break StopReason::EvaluationLimit;
        }
        if population.is_empty() {
            break StopReason::NoScoredParents;
        }
        if report.evolution_steps == config.max_generations {
            break StopReason::GenerationLimit;
        }
        report.evolution_steps += 1;
        let offspring = reproduce(&mut report, &population, remaining.min(capacity), &rng);
        if offspring.is_empty() {
            break StopReason::NoValidOffspring;
        }

        let first_offspring_id = report.counts.attempted;
        population.extend(report.evaluate(offspring, &mut evaluate));
        if report.interruption.is_some() {
            break StopReason::EvaluatorInterrupted;
        }
        population.sort_unstable_by(|&left, &right| report.compare_fitness(left, right));
        population.truncate(capacity);
        let reused = population
            .iter()
            .filter(|&&id| id < first_offspring_id)
            .count();
        if let Err(error) = record_reuse(reused) {
            report.interruption = Some(error);
            break StopReason::EvaluatorInterrupted;
        }
        report.counts.reused += reused;
        report.generations.push(population.clone());
    };
    report
}
