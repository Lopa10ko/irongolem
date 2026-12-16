//! Optional timings for a single search on the coordinating thread.
//! Backend time is part of evaluation. Parent selection, crossover and the
//! four mutation substeps are nested in offspring generation.

use std::{
    cell::RefCell,
    hash::{DefaultHasher, Hasher},
    time::Instant,
};

#[derive(Default, Debug, serde::Serialize)]
pub struct Timings {
    pub evaluation_ns: u64,
    pub backend_ns: u64,
    pub offspring_ns: u64,
    pub parent_selection_ns: u64,
    pub crossover_ns: u64,
    pub clone_ns: u64,
    pub change_ns: u64,
    pub verify_ns: u64,
    pub equality_ns: u64,
    pub survival_ns: u64,
    pub archive_ns: u64,
    pub history_ns: u64,
    pub populations: usize,
    pub score_digest: String,
}

thread_local! {
    static PROFILE: RefCell<(Timings, DefaultHasher)> = RefCell::default();
}

/// Return the current thread's totals and reset them for the next search.
pub fn take() -> Timings {
    let (mut timings, scores) = PROFILE.take();
    timings.score_digest = format!("{:016x}", scores.finish());
    timings
}

pub(super) fn scores(rows: &[super::Individual]) {
    PROFILE.with_borrow_mut(|(timings, hash)| {
        timings.populations += 1;
        hash.write_usize(rows.len());
        for ind in rows {
            let values = ind.fitness.multi_values().unwrap_or_default();
            hash.write_usize(values.len());
            for value in values {
                hash.write_u64(value.to_bits());
            }
        }
    });
}

pub(super) struct Timer(Instant, fn(&mut Timings) -> &mut u64);

impl Timer {
    pub(super) fn start(field: fn(&mut Timings) -> &mut u64) -> Self {
        Self(Instant::now(), field)
    }
}

impl Drop for Timer {
    fn drop(&mut self) {
        let elapsed = self.0.elapsed().as_nanos() as u64;
        PROFILE.with_borrow_mut(|(t, _)| *(self.1)(t) += elapsed);
    }
}
