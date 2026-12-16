use std::cmp::Ordering;

use super::operator::{OperatorBase, PopulationByUid, PopulationT};
use crate::golem::optimisers::genetic::params::{GPAlgorithmParameters, SelectionType};
use crate::golem::optimisers::genetic::rng::GeneticRng;
use crate::golem::optimisers::genetic::GraphRequirements;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum SelectionTypesEnum {
    Tournament,
    Spea2,
}

#[derive(Debug, Clone)]
pub struct Selection {
    base: OperatorBase,
}

impl Selection {
    pub fn new(parameters: GPAlgorithmParameters, requirements: GraphRequirements) -> Self {
        let multi = parameters.multi_objective;
        Self {
            base: OperatorBase::new(parameters.for_objective(multi), requirements),
        }
    }

    pub fn call(&self, population: PopulationT, pop_size: Option<usize>) -> PopulationT {
        let pop_size = pop_size.unwrap_or(self.base.parameters.pop_size);
        let rng = &self.base.rng;
        let selection_type = rng
            .random_choice(&self.base.parameters.selection_types)
            .unwrap_or(SelectionType::Tournament);
        match selection_type {
            SelectionType::Tournament => tournament_selection(population, pop_size, rng),
            SelectionType::Spea2 => spea2_selection(population, pop_size, rng),
            SelectionType::Custom(f) => f(&population, pop_size),
        }
    }
}

fn dedupe_by_uid(population: PopulationT) -> PopulationT {
    let mut unique = PopulationByUid::default();
    unique.extend(population);
    unique.individuals
}

pub(crate) fn tournament_winner<T: Clone>(
    population: &[T],
    original_size: usize,
    rng: &GeneticRng,
    compare: impl FnMut(&T, &T) -> Ordering,
) -> Option<T> {
    let group_size = ((original_size as f64) * 0.1).ceil() as usize;
    rng.sample(population, group_size.max(2))
        .into_iter()
        .max_by(compare)
}

pub fn tournament_selection(
    mut individuals: PopulationT,
    pop_size: usize,
    rng: &GeneticRng,
) -> PopulationT {
    individuals = dedupe_by_uid(individuals);
    if individuals.len() == 1 {
        return std::iter::repeat(individuals[0].clone())
            .take(pop_size)
            .collect();
    }
    if individuals.len() <= pop_size {
        return individuals;
    }

    let original_size = individuals.len();
    let mut chosen = Vec::new();
    let iterations_limit = pop_size * 10;
    for _ in 0..iterations_limit {
        if chosen.len() >= pop_size {
            break;
        }
        let best = tournament_winner(&individuals, original_size, rng, |a, b| {
            a.fitness.partial_cmp(&b.fitness).unwrap_or(Ordering::Equal)
        })
        .unwrap();
        individuals.retain(|ind| ind.uid != best.uid);
        chosen.push(best);
    }
    chosen
}

pub fn random_selection(population: PopulationT, pop_size: usize, rng: &GeneticRng) -> PopulationT {
    let population = dedupe_by_uid(population);
    if population.len() == 1 {
        return std::iter::repeat(population[0].clone())
            .take(pop_size)
            .collect();
    }
    if population.len() <= pop_size {
        return population;
    }
    rng.sample(&population, pop_size)
}

/// Select evaluated individuals by strength, then by objective-space density.
/// Exact ties use the stable population order. The RNG argument is retained
/// for compatibility with the other selection operators.
pub fn spea2_selection(
    individuals: PopulationT,
    pop_size: usize,
    _rng: &GeneticRng,
) -> PopulationT {
    if pop_size == 0 {
        return Vec::new();
    }
    let mut individuals = dedupe_by_uid(individuals);
    // A caller can explicitly request SPEA2 for prioritized scalar fitness.
    // In that case dominance defines a total order, so density cannot change rank.
    let scalar = !individuals
        .iter()
        .any(|i| i.fitness.multi_values().is_some());
    let mut dimensions = None;
    individuals.retain(|ind| {
        if scalar {
            return ind.fitness.is_valid() && ind.fitness.values().iter().all(|x| x.is_finite());
        }
        ind.fitness
            .multi_values()
            .is_some_and(|values| *dimensions.get_or_insert(values.len()) == values.len())
    });
    if individuals.len() == 1 {
        individuals.resize(pop_size, individuals[0].clone());
    }
    if individuals.len() <= pop_size {
        return individuals;
    }

    if scalar {
        individuals.sort_by(|a, b| b.fitness.partial_cmp(&a.fitness).unwrap_or(Ordering::Equal));
        individuals.truncate(pop_size);
        return individuals;
    }

    let scores: Vec<_> = individuals
        .iter()
        .map(|ind| ind.fitness.multi_values().expect("validated scores"))
        .collect();
    let raw = strength_ranks(&scores);
    let mut chosen: Vec<_> = (0..scores.len()).filter(|&i| raw[i] == 0).collect();
    match chosen.len().cmp(&pop_size) {
        Ordering::Less => {
            // Density is below one and decreases as distance increases, so
            // integer rank and descending distance give the same order.
            let k = scores.len().isqrt();
            let mut distances = Vec::with_capacity(scores.len() - 1);
            let mut remaining = Vec::new();
            for (i, &rank) in raw.iter().enumerate().filter(|(_, rank)| **rank != 0) {
                distances.clear();
                distances.extend(
                    (0..scores.len())
                        .filter(|&j| j != i)
                        .map(|j| distance(scores[i], scores[j])),
                );
                let (_, kth, _) = distances.select_nth_unstable_by(k - 1, f64::total_cmp);
                remaining.push((rank, *kth, i));
            }
            remaining.sort_by(|a, b| a.0.cmp(&b.0).then_with(|| b.1.total_cmp(&a.1)));
            chosen.extend(
                remaining
                    .into_iter()
                    .take(pop_size - chosen.len())
                    .map(|(_, _, i)| i),
            );
        }
        Ordering::Greater => trim_front(&scores, &mut chosen, pop_size),
        Ordering::Equal => {}
    }
    chosen.into_iter().map(|i| individuals[i].clone()).collect()
}

fn strength_ranks(scores: &[&[f64]]) -> Vec<usize> {
    use crate::golem::optimisers::fitness::dominates;

    let mut strength = vec![0; scores.len()];
    let mut dominators = vec![Vec::new(); scores.len()];
    for (i, &left) in scores.iter().enumerate() {
        for (j, &right) in scores.iter().enumerate().skip(i + 1) {
            if dominates(left, right) {
                strength[i] += 1;
                dominators[j].push(i);
            } else if dominates(right, left) {
                strength[j] += 1;
                dominators[i].push(j);
            }
        }
    }
    dominators
        .iter()
        .map(|row| row.iter().map(|&i| strength[i]).sum())
        .collect()
}

fn distance(left: &[f64], right: &[f64]) -> f64 {
    left.iter().zip(right).map(|(a, b)| (a - b).powi(2)).sum()
}

fn trim_front(scores: &[&[f64]], front: &mut Vec<usize>, target: usize) {
    let mut neighbors = vec![Vec::new(); scores.len()];
    for (pos, &i) in front.iter().enumerate() {
        for &j in &front[pos + 1..] {
            let d = distance(scores[i], scores[j]);
            neighbors[i].push((j, d));
            neighbors[j].push((i, d));
        }
        neighbors[i].sort_unstable_by(|a, b| a.1.total_cmp(&b.1));
    }

    while front.len() > target {
        let (position, _) = front
            .iter()
            .enumerate()
            .min_by(|(_, &a), (_, &b)| {
                neighbors[a]
                    .iter()
                    .zip(&neighbors[b])
                    .map(|(x, y)| x.1.total_cmp(&y.1))
                    .find(|&order| order != Ordering::Equal)
                    .unwrap_or(Ordering::Equal)
            })
            .expect("nonempty front");
        let removed = front.remove(position);
        for &i in front.iter() {
            neighbors[i].retain(|&(j, _)| j != removed);
        }
    }
}
