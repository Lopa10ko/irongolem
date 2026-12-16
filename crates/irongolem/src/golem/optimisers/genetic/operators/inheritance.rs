use std::collections::HashSet;

use super::{PopulationT, Selection};
use crate::golem::optimisers::history::Individual;

/// Which evaluated individuals may survive reproduction, before elitism.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Inheritance {
    /// Replace the previous population with offspring in evaluation order.
    #[default]
    Generational,
    /// Apply the configured selection to offspring and remaining parents.
    SteadyState,
}

impl Inheritance {
    pub fn select(
        self,
        parents: &[Individual],
        mut offspring: PopulationT,
        target: usize,
        selection: &Selection,
    ) -> PopulationT {
        if self == Self::SteadyState {
            let ids: HashSet<_> = offspring.iter().map(|i| i.uid.as_str()).collect();
            let remaining: Vec<_> = parents
                .iter()
                .filter(|parent| !ids.contains(parent.uid.as_str()))
                .cloned()
                .collect();
            offspring.extend(remaining);
            offspring = selection.call(offspring, Some(target));
        }
        offspring.truncate(target);
        offspring
    }
}
