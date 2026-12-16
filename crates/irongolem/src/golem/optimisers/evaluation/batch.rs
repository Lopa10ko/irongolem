use std::collections::HashMap;
use std::sync::Arc;

use rayon::prelude::*;
use serde_json::json;

use super::{
    split_individuals_to_evaluate, CpuEvaluator, MultiObjectiveBatch, MultiObjectiveResult,
};
use crate::golem::adapter::OptimizationAdapter;
use crate::golem::dag::ConvertedGraph;
use crate::golem::optimisers::genetic::cache::{align_results, GraphCache};
use crate::golem::optimisers::{
    to_fitness, EvaluationRequest, Fitness, Objective, OptimisationTimer, PopulationT,
};

type Dispatch<'a> =
    dyn FnMut(MultiObjectiveBatch<'_>) -> Result<Vec<MultiObjectiveResult>, String> + 'a;

/// A FIFO for two in-flight batches. Submit copies any borrowed input it needs
/// and returns before completion. A failed submit adds nothing. Collect consumes
/// the oldest submission even on error. Rows within a batch can be in any order.
pub trait AsyncBatchEvaluator {
    fn pending(&self) -> usize;
    fn submit(&mut self, batch: MultiObjectiveBatch<'_>) -> Result<(), String>;
    fn collect(&mut self) -> Result<Vec<MultiObjectiveResult>, String>;
}

enum Backend<'a> {
    Async(&'a mut dyn AsyncBatchEvaluator),
    Cpu(CpuEvaluator),
    External(Box<Dispatch<'a>>),
}

/// Cumulative work for this evaluator. Inherited scores need no request ID.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct BatchCounts {
    pub requests: usize,
    pub submitted: usize,
    pub batches: usize,
    pub failed: usize,
    pub hits: usize,
    pub inherited: usize,
}

/// One deterministic workload. Include the data, folds, fit seed, objective
/// implementation and precision in the scope. A layout alone cannot identify them.
pub struct MultiObjectiveCache<S> {
    scope: S,
    names: Vec<String>,
    quality_count: usize,
    entries: GraphCache<Fitness>,
}

impl<S> MultiObjectiveCache<S> {
    pub fn new(scope: S, objective: &Objective) -> Result<Self, String> {
        Self::bounded(scope, objective, usize::MAX)
    }

    /// Keep the first successful graphs up to the entry limit without eviction.
    /// Zero disables retention. The limit counts distinct keys, not bytes.
    pub fn bounded(scope: S, objective: &Objective, limit: usize) -> Result<Self, String> {
        validate_layout(objective)?;
        let (names, quality_count) = objective.metric_layout();
        Ok(Self {
            scope,
            names: names.to_vec(),
            quality_count,
            entries: GraphCache::bounded(limit),
        })
    }

    pub fn len(&self) -> usize {
        self.entries.len()
    }

    pub fn is_empty(&self) -> bool {
        self.len() == 0
    }
}

/// Scores pending individuals in bounded batches. The pool belongs to this
/// evaluator and takes precedence over the optimizer's default n_jobs.
pub struct MultiObjectiveEvaluator<'a> {
    objective: &'a Objective,
    backend: Backend<'a>,
    cache: Option<(&'a mut GraphCache<Fitness>, u64)>,
    limit: usize,
    counts: BatchCounts,
}

fn validate_layout(objective: &Objective) -> Result<(), String> {
    let (names, _) = objective.metric_layout();
    if !objective.is_multi_objective()
        || names.is_empty()
        || names.iter().collect::<std::collections::HashSet<_>>().len() != names.len()
    {
        return Err("Expected a multi-objective layout with distinct metric names".into());
    }
    Ok(())
}

impl<'a> MultiObjectiveEvaluator<'a> {
    pub fn cpu(objective: &'a Objective, workers: usize, limit: usize) -> Result<Self, String> {
        Self::new(objective, limit, || {
            Ok(Backend::Cpu(CpuEvaluator::new(workers)?))
        })
    }

    /// The callback owns device resources. Return one row per request in any
    /// order, or an error to stop the search without a CPU fallback.
    pub fn external(
        objective: &'a Objective,
        limit: usize,
        dispatch: impl FnMut(MultiObjectiveBatch<'_>) -> Result<Vec<MultiObjectiveResult>, String> + 'a,
    ) -> Result<Self, String> {
        Self::new(objective, limit, || {
            Ok(Backend::External(Box::new(dispatch)))
        })
    }

    /// Pipeline adjacent batches within each population. The optimizer waits
    /// for the entire population before updating selection, history or cache.
    pub fn asynchronous(
        objective: &'a Objective,
        limit: usize,
        queue: &'a mut dyn AsyncBatchEvaluator,
    ) -> Result<Self, String> {
        if queue.pending() != 0 {
            return Err("The evaluation queue must start empty".into());
        }
        Self::new(objective, limit, || Ok(Backend::Async(queue)))
    }

    fn new(
        objective: &'a Objective,
        limit: usize,
        backend: impl FnOnce() -> Result<Backend<'a>, String>,
    ) -> Result<Self, String> {
        validate_layout(objective)?;
        if limit == 0 {
            return Err("Batch size must be positive".into());
        }
        Ok(Self {
            objective,
            backend: backend()?,
            cache: None,
            limit,
            counts: BatchCounts::default(),
        })
    }

    /// Bind one restart. Only a strictly earlier restart can supply a score.
    pub fn with_cache<S: Eq>(
        mut self,
        cache: &'a mut MultiObjectiveCache<S>,
        scope: &S,
        restart: u64,
    ) -> Result<Self, String> {
        if &cache.scope != scope
            || self.objective.metric_layout() != (&cache.names, cache.quality_count)
        {
            return Err("Evaluation workload or metric layout changed".into());
        }
        self.cache = Some((&mut cache.entries, restart));
        Ok(self)
    }

    pub fn counts(&self) -> BatchCounts {
        self.counts
    }

    pub(crate) fn objective(&self) -> &Objective {
        self.objective
    }

    pub(crate) fn evaluate(
        &mut self,
        population: PopulationT,
        adapter: &dyn OptimizationAdapter,
        timer: &mut OptimisationTimer,
    ) -> Result<PopulationT, String> {
        let result = profile_step!(
            evaluation_ns,
            self.evaluate_population(population, adapter, timer)
        );
        if result.is_err() {
            if let Backend::Async(queue) = &mut self.backend {
                // Preserve the original error while releasing later submissions.
                for _ in 0..queue.pending() {
                    let _ = queue.collect();
                }
            }
        }
        result
    }

    fn evaluate_population(
        &mut self,
        population: PopulationT,
        adapter: &dyn OptimizationAdapter,
        timer: &mut OptimisationTimer,
    ) -> Result<PopulationT, String> {
        if timer.is_time_limit_reached(None) {
            return Err("Time limit reached before population evaluation".into());
        }
        let (mut pending, inherited) = split_individuals_to_evaluate(population);
        self.counts.inherited += inherited.len();
        let base = self.counts.requests;
        self.counts.requests += pending.len();
        let mut remaining = pending.iter_mut().enumerate();
        let capacity = self.limit.min(remaining.len());
        let indexed = self.cache.is_some() || !matches!(self.backend, Backend::Cpu(_));
        let mut fresh = Vec::with_capacity(capacity);
        let mut requests = Vec::new();
        let mut prior = Vec::new();
        let mut prior_requests = Vec::new();
        let mut staged = HashMap::new();
        let (metric_names, quality_count) = self.objective.metric_layout();

        loop {
            for (i, ind) in remaining.by_ref() {
                ind.graph = Arc::new(adapter.restore_graph(ind.graph.clone()));
                let id = base + i;
                ind.metadata.insert("evaluation_id".into(), json!(id));
                if indexed {
                    let graph = ConvertedGraph::from_graph(ind.graph.as_ref())?;
                    if let Some(hit) = self
                        .cache
                        .as_ref()
                        .and_then(|(entries, restart)| entries.lookup(&graph, *restart))
                    {
                        ind.set_fitness(hit.value.clone());
                        ind.metadata
                            .insert("cache_source_restart".into(), json!(hit.restart));
                        ind.metadata.insert("cache_source_id".into(), json!(hit.id));
                        self.counts.hits += 1;
                        continue;
                    }
                    requests.push(EvaluationRequest { id, graph });
                }
                fresh.push(ind);
                if fresh.len() == self.limit {
                    break;
                }
            }
            if fresh.is_empty() && prior.is_empty() {
                break;
            }
            if !fresh.is_empty() {
                if timer.is_time_limit_reached(None) {
                    return Err("Time limit reached before batch dispatch".into());
                }
                self.counts.batches += 1;
                self.counts.submitted += fresh.len();
            }
            let batch = MultiObjectiveBatch {
                requests: &requests,
                metric_names,
                quality_count,
            };
            let replies = profile_step!(
                backend_ns,
                match &mut self.backend {
                    Backend::Cpu(workers) => {
                        let objective = self.objective;
                        workers.0.install(|| {
                            fresh.par_iter_mut().for_each(|ind| {
                                ind.set_fitness(objective.evaluate(ind.graph.clone()));
                            });
                        });
                        None
                    }
                    Backend::External(dispatch) => Some(dispatch(batch)?),
                    Backend::Async(queue) => {
                        if !fresh.is_empty() {
                            queue.submit(batch)?;
                        }
                        // Collect the previous batch while the new one runs. An empty
                        // input at the end brings back the last outstanding batch.
                        std::mem::swap(&mut prior, &mut fresh);
                        std::mem::swap(&mut prior_requests, &mut requests);
                        if fresh.is_empty() {
                            continue;
                        }
                        Some(queue.collect()?)
                    }
                }
            );
            if let Some(replies) = replies {
                let replies = align_results(&requests, replies, |row| row.id)?;
                for (ind, reply) in fresh.iter_mut().zip(replies) {
                    if let Ok(row) = reply.fitness {
                        if row.len() != metric_names.len() {
                            return Err(format!("Wrong metric count for request {}", reply.id));
                        }
                        ind.set_fitness(to_fitness(&row, true));
                    }
                }
            }
            if let Some((entries, _)) = &self.cache {
                for (request, ind) in requests.drain(..).zip(&fresh) {
                    if ind.fitness.is_valid() && entries.can_stage(&request.graph, staged.len()) {
                        staged.entry(request.graph).or_insert(request.id);
                    }
                }
            }
            requests.clear();
            fresh.clear();
        }
        // Keep only keys and IDs until all chunks succeed. Rows own the scores.
        if let Some((entries, restart)) = &mut self.cache {
            for (graph, id) in staged {
                entries.insert(graph, *restart, id, pending[id - base].fitness.clone());
            }
        }
        #[cfg(feature = "search-profile")]
        super::super::profile::scores(&pending);
        let count = pending.len();
        pending.retain(|i| i.fitness.is_valid());
        self.counts.failed += count - pending.len();
        pending.extend(inherited);
        Ok(pending)
    }
}
