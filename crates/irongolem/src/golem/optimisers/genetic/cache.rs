use std::collections::{hash_map::Entry, HashMap, HashSet};

use rayon::prelude::*;
use rayon::{ThreadPool, ThreadPoolBuilder};

use super::{EvaluationRequest, EvaluationResult};
use crate::golem::dag::ConvertedGraph;

/// A private, reusable worker pool for independent CPU objectives.
pub struct CpuEvaluator(ThreadPool);

impl CpuEvaluator {
    pub fn new(workers: usize) -> Result<Self, String> {
        if workers == 0 {
            return Err("A CPU evaluator needs at least one worker".into());
        }
        ThreadPoolBuilder::new()
            .num_threads(workers)
            .build()
            .map(Self)
            .map_err(|error| error.to_string())
    }

    /// Preserves request order even when objectives finish out of order.
    pub fn evaluate(
        &self,
        requests: &[EvaluationRequest],
        objective: impl Fn(&ConvertedGraph) -> Result<f64, String> + Sync,
    ) -> Vec<EvaluationResult> {
        self.0.install(|| {
            requests
                .par_iter()
                .map(|request| EvaluationResult {
                    id: request.id,
                    fitness: objective(&request.graph),
                })
                .collect()
        })
    }
}

/// One deterministic workload, shared across independent search restarts.
///
/// Include every input that can change a score in the scope (e.g. data, folds,
/// objective, fit seed and trial). Start a new cache when any of them changes.
/// Keys are exact ordered graphs. No graph canonicalization is assumed.
pub struct EvaluationCache<S, P = ()> {
    scope: S,
    entries: HashMap<ConvertedGraph, Saved<P>>,
}

struct Saved<P> {
    restart: u64,
    id: usize,
    fitness: f64,
    payload: P,
}

/// The current individual's result and the original evaluation's provenance.
pub struct CacheHit<'a, P> {
    pub result: EvaluationResult,
    pub source_restart: u64,
    pub source_id: usize,
    pub payload: &'a P,
}

impl<S: Eq, P> EvaluationCache<S, P> {
    pub fn new(scope: S) -> Self {
        Self {
            scope,
            entries: HashMap::new(),
        }
    }

    /// Import a completed fresh evaluation. The caller verifies any external
    /// deadlines and the origin of the result. The first finite success wins.
    pub fn record(
        &mut self,
        scope: &S,
        restart: u64,
        graph: &ConvertedGraph,
        result: &EvaluationResult,
        payload: P,
    ) -> bool {
        let Ok(fitness) = result.fitness else {
            return false;
        };
        if scope != &self.scope || !fitness.is_finite() {
            return false;
        }
        let Entry::Vacant(slot) = self.entries.entry(graph.clone()) else {
            return false;
        };
        slot.insert(Saved {
            restart,
            id: result.id,
            fitness,
            payload,
        });
        true
    }

    pub fn lookup(
        &self,
        scope: &S,
        restart: u64,
        request: &EvaluationRequest,
    ) -> Option<CacheHit<'_, P>> {
        if scope != &self.scope {
            return None;
        }
        let saved = self.entries.get(&request.graph)?;
        (saved.restart < restart).then_some(CacheHit {
            result: EvaluationResult {
                id: request.id,
                fitness: Ok(saved.fitness),
            },
            source_restart: saved.restart,
            source_id: saved.id,
            payload: &saved.payload,
        })
    }
}

impl<S: Eq> EvaluationCache<S> {
    /// Dispatch only misses, then return one result per request in input order.
    /// A malformed or interrupted batch contributes no entries. Individual
    /// failures remain visible to the optimizer and can be retried next time.
    pub fn evaluate_batch(
        &mut self,
        scope: &S,
        restart: u64,
        requests: &[EvaluationRequest],
        dispatch: impl FnOnce(&[EvaluationRequest]) -> Result<Vec<EvaluationResult>, String>,
    ) -> Result<Vec<EvaluationResult>, String> {
        if scope != &self.scope {
            return Err("Evaluation workload changed".into());
        }
        let mut ids = HashSet::with_capacity(requests.len());
        let mut results = Vec::with_capacity(requests.len());
        let mut missing = Vec::new();
        for request in requests {
            if !ids.insert(request.id) {
                return Err("Duplicate evaluation request ID".into());
            }
            let hit = self.lookup(scope, restart, request);
            if hit.is_none() {
                missing.push(request.clone());
            }
            results.push(hit.map(|hit| hit.result));
        }
        if !missing.is_empty() {
            let replies = dispatch(&missing)?;
            let count = replies.len();
            let mut by_id: HashMap<_, _> = replies.into_iter().map(|r| (r.id, r)).collect();
            if count != missing.len() || missing.iter().any(|r| !by_id.contains_key(&r.id)) {
                return Err("Expected exactly one result per missing request ID".into());
            }
            for (slot, request) in results.iter_mut().zip(requests) {
                if slot.is_none() {
                    let result = by_id.remove(&request.id).expect("validated response");
                    self.record(scope, restart, &request.graph, &result, ());
                    *slot = Some(result);
                }
            }
        }
        Ok(results
            .into_iter()
            .map(|r| r.expect("resolved request"))
            .collect())
    }
}
