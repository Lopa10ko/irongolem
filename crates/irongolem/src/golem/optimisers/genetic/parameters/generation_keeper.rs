use std::time::Instant;

use crate::golem::optimisers::archive::{HallOfFame, ParetoFront};
use crate::golem::optimisers::genetic::operators::PopulationT;
use crate::golem::optimisers::objective::Objective;

const PARETO_MAX_POP_SIZE_MULTIPLIER: usize = 5;

pub trait ImprovementWatcher {
    fn stagnation_iter_count(&self) -> usize;
    fn stagnation_time_duration(&self) -> f64;
    fn is_any_improved(&self) -> bool;
    fn is_quality_improved(&self) -> bool;
    fn is_complexity_improved(&self) -> bool;
}

enum Archive {
    Hall(HallOfFame),
    Pareto(ParetoFront),
}

impl Archive {
    fn update(&mut self, population: &PopulationT) {
        match self {
            Archive::Hall(h) => h.update(population),
            Archive::Pareto(p) => p.update(population),
        }
    }

    fn items(&self) -> &[crate::golem::optimisers::history::Individual] {
        match self {
            Archive::Hall(h) => &h.items,
            Archive::Pareto(p) => &p.items,
        }
    }
}

pub struct GenerationKeeper {
    quality_count: usize,
    generation_num: usize,
    stagnation_counter: usize,
    stagnation_start: Instant,
    metrics_improvement: Vec<bool>,
    archive: Archive,
}

impl GenerationKeeper {
    pub fn new(objective: Option<Objective>) -> Self {
        Self::with_keep_n_best(objective, 1)
    }

    pub fn with_keep_n_best(objective: Option<Objective>, keep_n_best: usize) -> Self {
        let count = objective.as_ref().map_or(0, |o| o.metric_names().len());
        let quality_count = objective.as_ref().map_or(0, |o| o.quality_metrics().len());
        let archive = if objective
            .as_ref()
            .is_some_and(Objective::is_multi_objective)
        {
            Archive::Pareto(ParetoFront::for_objective(
                keep_n_best.saturating_mul(PARETO_MAX_POP_SIZE_MULTIPLIER),
                count,
            ))
        } else {
            Archive::Hall(HallOfFame::new(keep_n_best.max(1)))
        };
        Self {
            quality_count,
            generation_num: 0,
            stagnation_counter: 0,
            stagnation_start: Instant::now(),
            metrics_improvement: vec![false; count],
            archive,
        }
    }

    pub fn with_initial_generation(mut self, population: PopulationT) -> Self {
        self.append(&population);
        self
    }

    pub fn generation_num(&self) -> usize {
        self.generation_num
    }

    pub fn best_individuals(&self) -> Vec<crate::golem::optimisers::history::Individual> {
        self.archive.items().to_vec()
    }

    pub fn stagnation_iter_count(&self) -> usize {
        self.stagnation_counter
    }

    pub fn stagnation_time_duration(&self) -> f64 {
        self.stagnation_start.elapsed().as_secs_f64() / 60.0
    }

    pub fn is_any_improved(&self) -> bool {
        ImprovementWatcher::is_any_improved(self)
    }

    pub fn is_quality_improved(&self) -> bool {
        ImprovementWatcher::is_quality_improved(self)
    }

    pub fn is_complexity_improved(&self) -> bool {
        ImprovementWatcher::is_complexity_improved(self)
    }

    /// Update the archive without consuming a generation or changing stagnation.
    pub fn update_archive(&mut self, population: &PopulationT) {
        let previous = self.worst_values();
        self.archive.update(population);
        let current = self.worst_values();
        for (improved, (before, after)) in self
            .metrics_improvement
            .iter_mut()
            .zip(previous.into_iter().zip(current))
        {
            *improved = after < before;
        }
    }

    pub fn append(&mut self, population: &PopulationT) {
        self.update_archive(population);
        self.generation_num += 1;
        if self.is_any_improved() || self.generation_num == 1 {
            self.stagnation_start = Instant::now();
            self.stagnation_counter = 0;
        } else {
            self.stagnation_counter += 1;
        }
    }

    fn worst_values(&self) -> Vec<f64> {
        let items = self.archive.items();
        if items.is_empty() {
            return vec![f64::INFINITY; self.metrics_improvement.len()];
        }
        let mut worst = vec![f64::NEG_INFINITY; self.metrics_improvement.len()];
        for item in items {
            let values = item.fitness.values();
            for (index, value) in worst.iter_mut().enumerate() {
                *value = value.max(values.get(index).copied().unwrap_or(f64::INFINITY));
            }
        }
        worst
    }
}

impl ImprovementWatcher for GenerationKeeper {
    fn stagnation_iter_count(&self) -> usize {
        self.stagnation_counter
    }

    fn stagnation_time_duration(&self) -> f64 {
        self.stagnation_start.elapsed().as_secs_f64() / 60.0
    }

    fn is_any_improved(&self) -> bool {
        self.metrics_improvement.contains(&true)
    }

    fn is_quality_improved(&self) -> bool {
        self.metrics_improvement[..self.quality_count].contains(&true)
    }

    fn is_complexity_improved(&self) -> bool {
        self.metrics_improvement[self.quality_count..].contains(&true)
    }
}
