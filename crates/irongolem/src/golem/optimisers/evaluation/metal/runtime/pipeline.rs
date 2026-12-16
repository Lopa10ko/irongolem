use std::collections::VecDeque;
use std::time::Instant;

use metal_rs::{objc::rc::autoreleasepool, Buffer};
use serde::Serialize;

use super::{compact, scores, uptime_ns, DispatchStats, InFlight, MetalEvaluator, RegressionData};
use crate::golem::optimisers::{AsyncBatchEvaluator, MultiObjectiveBatch, MultiObjectiveResult};

/// Timestamps on the host uptime clock. Preparation includes packing and
/// copying inputs. Submission-to-collection time can include other work.
#[derive(Clone, Copy, Debug, Serialize)]
pub struct PipelineStats {
    pub dispatch: DispatchStats,
    pub prep_start_ns: u64,
    pub prep_end_ns: u64,
    pub gpu_start_ns: u64,
    pub gpu_end_ns: u64,
    pub collected_ns: u64,
}

struct Submission {
    flight: InFlight,
    ids: Vec<usize>,
    prep_start_ns: u64,
}

/// Two single-use command buffers share a queue. Each data buffer is limited
/// to half the total budget, rounded down to whole pages. The immutable input
/// and host-side graph metadata are outside that budget.
pub struct MetalPipeline<'a> {
    gpu: MetalEvaluator,
    data: &'a RegressionData,
    queue: VecDeque<Submission>,
    free: Vec<Buffer>,
    last: Option<PipelineStats>,
}

impl<'a> MetalPipeline<'a> {
    pub fn new(
        registry_id: u64,
        byte_limit: u64,
        groups: usize,
        data: &'a RegressionData,
    ) -> Result<Self, String> {
        let gpu = MetalEvaluator::optimized(registry_id, byte_limit / 2, groups)?;
        if gpu.byte_limit == 0 {
            return Err("Metal memory limit cannot fit two pages".into());
        }
        Ok(Self {
            gpu,
            data,
            queue: VecDeque::with_capacity(2),
            free: Vec::with_capacity(2),
            last: None,
        })
    }

    /// Includes idle buffers retained for reuse.
    pub fn allocated_bytes(&self) -> u64 {
        self.free.iter().map(|b| b.allocated_size()).sum::<u64>()
            + self
                .queue
                .iter()
                .map(|s| s.flight.stats.allocated_bytes)
                .sum::<u64>()
    }

    /// Free only buffers whose GPU commands have already completed.
    pub fn release_idle_buffers(&mut self) {
        self.free.clear();
    }

    pub fn last_completion(&self) -> Option<PipelineStats> {
        self.last
    }
}

impl AsyncBatchEvaluator for MetalPipeline<'_> {
    fn pending(&self) -> usize {
        self.queue.len()
    }

    fn submit(&mut self, batch: MultiObjectiveBatch<'_>) -> Result<(), String> {
        if self.queue.len() == 2 {
            return Err("Both Metal slots are in use".into());
        }
        if batch.requests.is_empty() {
            return Err("Cannot enqueue an empty batch".into());
        }
        let prep_start_ns = uptime_ns();
        let clock = Instant::now();
        let graphs = compact(&batch)?;
        let ids = batch.requests.iter().map(|r| r.id).collect();
        let pack_ns = clock.elapsed().as_nanos() as u64;
        let flight = autoreleasepool(|| {
            self.gpu
                .enqueue(&self.data.samples, &graphs, pack_ns, self.free.pop())
        })?;
        self.queue.push_back(Submission {
            flight,
            ids,
            prep_start_ns,
        });
        Ok(())
    }

    fn collect(&mut self) -> Result<Vec<MultiObjectiveResult>, String> {
        self.last = None;
        let submission = self.queue.pop_front().ok_or("Metal queue is empty")?;
        let prep_end_ns = submission.flight.prep_end_ns;
        let (rows, completed) = autoreleasepool(|| {
            submission
                .flight
                .finish(|outputs| scores(submission.ids.into_iter(), outputs))
        })?;
        self.free.push(completed.buffer);
        self.last = Some(PipelineStats {
            dispatch: completed.stats,
            prep_start_ns: submission.prep_start_ns,
            prep_end_ns,
            gpu_start_ns: completed.gpu_start_ns,
            gpu_end_ns: completed.gpu_end_ns,
            collected_ns: uptime_ns(),
        });
        Ok(rows)
    }
}

impl Drop for MetalPipeline<'_> {
    fn drop(&mut self) {
        for submission in &self.queue {
            submission.flight.command.wait_until_completed();
        }
    }
}
