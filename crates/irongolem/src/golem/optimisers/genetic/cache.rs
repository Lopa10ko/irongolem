use std::collections::{hash_map::Entry, HashMap, HashSet};

use super::{EvaluationRequest, EvaluationResult};
use crate::golem::dag::ConvertedGraph;

/// Validate the entire reply before any result is applied or cached.
pub(crate) fn align_results<T>(
    requests: &[EvaluationRequest],
    replies: Vec<T>,
    id: impl Fn(&T) -> usize,
) -> Result<Vec<T>, String> {
    let error = "Expected exactly one result per missing request ID";
    if replies.len() != requests.len() {
        return Err(error.into());
    }
    if requests.iter().zip(&replies).all(|(r, v)| r.id == id(v)) {
        return Ok(replies);
    }
    let mut by_id: HashMap<_, _> = replies.into_iter().map(|r| (id(&r), r)).collect();
    requests
        .iter()
        .map(|r| by_id.remove(&r.id).ok_or_else(|| error.into()))
        .collect()
}

/// One deterministic workload, shared across independent search restarts.
///
/// Include every input that can change a score in the scope (e.g. data, folds,
/// objective, fit seed and trial). Start a new cache when any of them changes.
/// Keys are exact ordered graphs. No graph canonicalization is assumed.
///
/// ```
/// use irongolem::golem::dag::{ConvertedGraph, ConvertedNode};
/// use irongolem::golem::optimisers::{CpuEvaluator, EvaluationCache, EvaluationRequest};
/// # fn main() -> Result<(), String> {
/// let workers = CpuEvaluator::new(2)?;
/// let scope = ("node count", 1);
/// let mut cache = EvaluationCache::new(scope);
/// let mut request = EvaluationRequest {
///     id: 12,
///     graph: ConvertedGraph {
///         nodes: vec![ConvertedNode { name: "a".into(), params: Default::default() }],
///         edges: vec![],
///     },
/// };
/// cache.evaluate_batch(&scope, 1, std::slice::from_ref(&request), |misses| {
///     Ok(workers.evaluate(misses, |graph| Ok(graph.nodes.len() as f64)))
/// })?;
/// request.id = 3;
/// let hit = cache.lookup(&scope, 2, &request).unwrap();
/// assert_eq!((hit.source_id, hit.result.id), (12, 3));
/// assert_eq!(hit.result.fitness, Ok(1.0));
/// # Ok(())
/// # }
/// ```
pub struct EvaluationCache<S, P = ()> {
    scope: S,
    entries: GraphCache<(f64, P)>,
}

pub(crate) struct Saved<T> {
    pub restart: u64,
    pub id: usize,
    pub value: T,
}

/// Shared by the scalar and vector paths. Callers validate scores before insertion.
pub(crate) struct GraphCache<T> {
    entries: HashMap<ConvertedGraph, Saved<T>>,
    limit: usize,
}

impl<T> GraphCache<T> {
    pub fn new() -> Self {
        Self::bounded(usize::MAX)
    }

    pub fn bounded(limit: usize) -> Self {
        Self {
            entries: HashMap::new(),
            limit,
        }
    }

    pub fn len(&self) -> usize {
        self.entries.len()
    }

    pub fn can_stage(&self, graph: &ConvertedGraph, staged: usize) -> bool {
        staged < self.limit - self.len() && !self.entries.contains_key(graph)
    }

    pub fn insert(&mut self, graph: ConvertedGraph, restart: u64, id: usize, value: T) -> bool {
        if self.len() == self.limit {
            return false;
        }
        let Entry::Vacant(slot) = self.entries.entry(graph) else {
            return false;
        };
        slot.insert(Saved { restart, id, value });
        true
    }

    pub fn lookup(&self, graph: &ConvertedGraph, restart: u64) -> Option<&Saved<T>> {
        self.entries
            .get(graph)
            .filter(|saved| saved.restart < restart)
    }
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
            entries: GraphCache::new(),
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
        scope == &self.scope && self.insert(restart, graph.clone(), result, payload)
    }

    fn insert(
        &mut self,
        restart: u64,
        graph: ConvertedGraph,
        result: &EvaluationResult,
        payload: P,
    ) -> bool {
        let Ok(fitness) = result.fitness else {
            return false;
        };
        if !fitness.is_finite() {
            return false;
        }
        self.entries
            .insert(graph, restart, result.id, (fitness, payload))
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
        let saved = self.entries.lookup(&request.graph, restart)?;
        Some(CacheHit {
            result: EvaluationResult {
                id: request.id,
                fitness: Ok(saved.value.0),
            },
            source_restart: saved.restart,
            source_id: saved.id,
            payload: &saved.value.1,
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
            let replies = align_results(&missing, dispatch(&missing)?, |row| row.id)?;
            for (slot, (request, result)) in results
                .iter_mut()
                .filter(|slot| slot.is_none())
                .zip(missing.into_iter().zip(replies))
            {
                self.insert(restart, request.graph, &result, ());
                *slot = Some(result);
            }
        }
        Ok(results
            .into_iter()
            .map(|r| r.expect("resolved request"))
            .collect())
    }
}
