/// Coordinating-thread counts, reset with the usual search profile.
#[derive(Debug, Default, serde::Serialize)]
pub struct Variation {
    pub mutation_attempts: usize,
    pub rejected_mutations: usize,
    pub unchanged_mutations: usize,
    pub insertions: usize,
    pub deletions: usize,
    pub edges: usize,
    pub other_mutations: usize,
    pub skipped_pairs: usize,
    pub crossover_attempts: usize,
    pub unchanged_pairs: usize,
    pub rejected_pairs: usize,
    pub accepted_pairs: usize,
    pub map_conversions: usize,
}

pub(crate) fn observe(f: impl FnOnce(&mut Variation)) {
    PROFILE.with_borrow_mut(|(t, _)| f(&mut t.variation));
}
