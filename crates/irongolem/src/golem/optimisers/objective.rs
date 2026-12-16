use std::collections::HashMap;
use std::sync::Arc;

use serde::{Deserialize, Serialize};

use super::fitness::{null_fitness, to_fitness, Fitness};
use crate::golem::dag::GraphDelegate;

pub type MetricFn = Arc<dyn Fn(Arc<GraphDelegate>) -> f64 + Send + Sync>;

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct ObjectiveInfo {
    #[serde(default)]
    pub is_multi_objective: bool,
    #[serde(default)]
    pub metric_names: Vec<String>,
}

type CheckedMetric = Arc<dyn Fn(Arc<GraphDelegate>) -> Option<f64> + Send + Sync>;

#[derive(Clone)]
pub struct Objective {
    names: Vec<String>,
    quality_count: usize,
    is_multi_objective: bool,
    evaluators: Vec<Option<CheckedMetric>>,
}

impl Objective {
    pub fn new(metrics: HashMap<String, String>) -> Self {
        Self::from_metrics(metrics, HashMap::new(), false)
    }

    /// Minimize quality metrics first, then complexity metrics. Names within
    /// each group are sorted because the input maps have no stable order.
    pub fn multi_objective(
        quality_metrics: HashMap<String, String>,
        complexity_metrics: HashMap<String, String>,
    ) -> Self {
        Self::from_metrics(quality_metrics, complexity_metrics, true)
    }

    fn from_metrics(
        quality: HashMap<String, String>,
        complexity: HashMap<String, String>,
        is_multi_objective: bool,
    ) -> Self {
        let quality_count = quality.len();
        let mut names: Vec<_> = quality.into_keys().chain(complexity.into_keys()).collect();
        names[..quality_count].sort_unstable();
        names[quality_count..].sort_unstable();
        Self {
            evaluators: vec![None; names.len()],
            names,
            quality_count,
            is_multi_objective,
        }
    }

    fn register(mut self, name: String, evaluator: CheckedMetric) -> Self {
        if let Some(position) = self.names.iter().position(|key| *key == name) {
            self.evaluators[position] = Some(evaluator);
        }
        self
    }

    pub fn with_evaluator(self, name: impl Into<String>, evaluator: MetricFn) -> Self {
        self.register(name.into(), Arc::new(move |graph| Some(evaluator(graph))))
    }

    /// An error invalidates this individual and skips the remaining metrics.
    pub fn with_fallible_evaluator<E>(
        self,
        name: impl Into<String>,
        evaluator: impl Fn(Arc<GraphDelegate>) -> Result<f64, E> + Send + Sync + 'static,
    ) -> Self {
        self.register(name.into(), Arc::new(move |graph| evaluator(graph).ok()))
    }

    pub fn metric_names(&self) -> Vec<String> {
        self.names.clone()
    }

    pub(crate) fn metric_layout(&self) -> (&[String], usize) {
        (&self.names, self.quality_count)
    }

    pub fn quality_metrics(&self) -> Vec<String> {
        self.names[..self.quality_count].to_vec()
    }

    pub fn complexity_metrics(&self) -> Vec<String> {
        self.names[self.quality_count..].to_vec()
    }

    pub fn is_multi_objective(&self) -> bool {
        self.is_multi_objective
    }

    pub(crate) fn same_metrics(&self, other: &Self) -> bool {
        self.is_multi_objective == other.is_multi_objective
            && self.quality_count == other.quality_count
            && self.names == other.names
    }

    pub fn get_info(&self) -> ObjectiveInfo {
        ObjectiveInfo {
            is_multi_objective: self.is_multi_objective,
            metric_names: self.metric_names(),
        }
    }

    pub fn evaluate(&self, graph: Arc<GraphDelegate>) -> Fitness {
        if self.names.is_empty() && !self.is_multi_objective {
            return Fitness::valid_fitness();
        }
        let mut values = Vec::with_capacity(self.names.len());
        for metric in &self.evaluators {
            let Some(score) = metric
                .as_ref()
                .and_then(|f| f(graph.clone()))
                .filter(|v| v.is_finite())
            else {
                return null_fitness();
            };
            values.push(score);
        }
        to_fitness(&values, self.is_multi_objective)
    }
}

pub struct ObjectiveEvaluate {
    pub objective: Objective,
}

impl ObjectiveEvaluate {
    pub fn new(objective: Objective) -> Self {
        Self { objective }
    }

    pub fn evaluate(&self, graph: Arc<GraphDelegate>) -> Fitness {
        self.objective.evaluate(graph)
    }
}

impl std::ops::Deref for ObjectiveEvaluate {
    type Target = Objective;

    fn deref(&self) -> &Self::Target {
        &self.objective
    }
}
