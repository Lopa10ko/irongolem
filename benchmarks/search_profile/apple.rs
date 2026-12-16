mod fixture;
mod memory;

use fixture::{dataset, objective, signature, Case, SAMPLES, STEPS};
use irongolem::golem::optimisers::{
    metal::{MetalEvaluator, MetalPipeline, RegressionData},
    profile, AsyncBatchEvaluator, CpuEvaluator, MultiObjectiveBatch, MultiObjectiveCache,
    MultiObjectiveEvaluator, MultiObjectiveResult, Objective,
};
use memory::snapshot;
use serde_json::{json, Value};
use std::time::Instant;

const GROUPS: usize = 16;
const LIMIT: u64 = 1 << 20;
const BATCH: usize = 128;

#[derive(Default)]
struct DeviceStats {
    peak: u64,
    count: usize,
    overlap: u64,
    pairs: usize,
    prior: Option<(u64, u64)>,
}

struct Queued<'a> {
    gpu: MetalPipeline<'a>,
    stats: DeviceStats,
}

impl AsyncBatchEvaluator for Queued<'_> {
    fn pending(&self) -> usize {
        self.gpu.pending()
    }
    fn submit(&mut self, batch: MultiObjectiveBatch<'_>) -> Result<(), String> {
        self.gpu.submit(batch)?;
        self.stats.peak = self.stats.peak.max(self.gpu.allocated_bytes());
        Ok(())
    }
    fn collect(&mut self) -> Result<Vec<MultiObjectiveResult>, String> {
        let rows = self.gpu.collect()?;
        let timing = self
            .gpu
            .last_completion()
            .ok_or("Missing Metal completion")?;
        if timing.dispatch.gpu_ns == 0 {
            return Err("No GPU execution time".into());
        }
        if let Some((start, end)) = self.stats.prior {
            self.stats.pairs += 1;
            self.stats.overlap += end
                .min(timing.prep_end_ns)
                .saturating_sub(start.max(timing.prep_start_ns));
        }
        self.stats.prior = (self.pending() > 0).then_some((timing.gpu_start_ns, timing.gpu_end_ns));
        self.stats.count += 1;
        Ok(rows)
    }
}

enum Engine<'a> {
    Cpu(CpuEvaluator),
    Sync(Box<MetalEvaluator>, DeviceStats),
    Async(Box<Queued<'a>>),
}

impl<'a> Engine<'a> {
    fn new(name: &str, device: u64, data: &'a RegressionData) -> Result<Self, String> {
        Ok(match name {
            "cpu_2" => Self::Cpu(CpuEvaluator::new(2)?),
            "cpu_8" => Self::Cpu(CpuEvaluator::new(8)?),
            "sync" => Self::Sync(
                Box::new(MetalEvaluator::optimized(device, LIMIT, GROUPS)?),
                DeviceStats::default(),
            ),
            "async" => Self::Async(Box::new(Queued {
                gpu: MetalPipeline::new(device, LIMIT, GROUPS, data)?,
                stats: DeviceStats::default(),
            })),
            _ => return Err("Unknown backend".into()),
        })
    }
    fn evaluator<'s>(
        &'s mut self,
        obj: &'s Objective,
        data: &'s RegressionData,
    ) -> Result<MultiObjectiveEvaluator<'s>, String> {
        match self {
            Self::Cpu(pool) => MultiObjectiveEvaluator::external(obj, BATCH, |batch| {
                data.evaluate_cpu(pool, batch)
            }),
            Self::Sync(gpu, stats) => MultiObjectiveEvaluator::external(obj, BATCH, |batch| {
                let rows = gpu.evaluate(data, batch)?;
                let timing = gpu.last_dispatch().ok_or("Missing Metal dispatch")?;
                if timing.gpu_ns == 0 {
                    return Err("No GPU execution time".into());
                }
                stats.count += 1;
                stats.peak = stats.peak.max(timing.allocated_bytes);
                Ok(rows)
            }),
            Self::Async(queue) => MultiObjectiveEvaluator::asynchronous(obj, BATCH, queue.as_mut()),
        }
    }

    fn finish(&mut self, batches: usize) -> Result<DeviceStats, String> {
        let stats = match self {
            Self::Cpu(_) => return Ok(DeviceStats::default()),
            Self::Sync(gpu, stats) => {
                gpu.release_buffer();
                std::mem::take(stats)
            }
            Self::Async(q) => {
                if q.pending() != 0 {
                    return Err("Undrained search".into());
                }
                q.gpu.release_idle_buffers();
                std::mem::take(&mut q.stats)
            }
        };
        if stats.count != batches || stats.peak > LIMIT || (batches > 0 && stats.peak == 0) {
            return Err("Metal dispatch count or byte limit mismatch".into());
        }
        Ok(stats)
    }
}

fn trial(case: Case, prime: usize, name: &str, device: u64) -> Result<Value, String> {
    let setup = Instant::now();
    let data = dataset()?;
    let obj = objective();
    let mut engine = Engine::new(name, device, &data)?;
    let scope = (
        "branch-integer-v1",
        SAMPLES,
        name,
        device,
        GROUPS,
        case.seed,
        case.population,
        case.length,
    );
    let mut cache = MultiObjectiveCache::new(scope, &obj)?;
    let setup_ns = setup.elapsed().as_nanos() as u64;
    let initial = snapshot()?;
    let mut prime_ns = 0;
    if prime > 0 {
        let start = Instant::now();
        let mut opt = case.optimizer(&obj, prime);
        let mut eval = engine
            .evaluator(&obj, &data)?
            .with_cache(&mut cache, &scope, 1)?;
        opt.optimise_batched(&mut eval).map_err(|e| e.to_string())?;
        let counts = eval.counts();
        drop(eval);
        engine.finish(counts.batches)?;
        if counts.failed != 0 || counts.submitted != case.population * (prime + 1) {
            return Err(format!("Incomplete priming {counts:?}"));
        }
        drop(opt);
        prime_ns = start.elapsed().as_nanos() as u64;
    }
    let primed = cache.len();
    profile::take();
    let before = snapshot()?;
    let start = Instant::now();
    let mut opt = case.optimizer(&obj, STEPS);
    let mut eval = engine
        .evaluator(&obj, &data)?
        .with_cache(&mut cache, &scope, 2)?;
    let init_ns = start.elapsed().as_nanos() as u64;
    let front = opt.optimise_batched(&mut eval).map_err(|e| e.to_string())?;
    let elapsed_ns = start.elapsed().as_nanos() as u64;
    let after = snapshot()?;
    let times = profile::take();
    let counts = eval.counts();
    drop(eval);
    let gpu = engine.finish(counts.batches)?;
    if counts.failed != 0
        || counts.inherited != 0
        || counts.requests != case.population * (STEPS + 1)
        || counts.hits + counts.submitted != counts.requests
        || times.populations != STEPS + 1
        || (prime == 0 && counts.hits != 0)
        || (prime == STEPS && counts.submitted != 0)
        || (prime == 3 && (counts.hits == 0 || counts.submitted == 0))
    {
        return Err(format!("Invalid search work: {counts:?}"));
    }
    let other_ns = elapsed_ns
        .checked_sub(
            init_ns
                + times.evaluation_ns
                + times.offspring_ns
                + times.survival_ns
                + times.archive_ns
                + times.history_ns,
        )
        .ok_or("Overlapping search stages")?;
    let host_ns = times
        .evaluation_ns
        .checked_sub(times.backend_ns)
        .ok_or("Backend exceeds evaluation")?;
    let trace = signature(&opt, &front, case)?;
    let entries = cache.len();
    drop(front);
    drop(opt);
    let released = snapshot()?;
    drop(cache);
    let empty = snapshot()?;
    Ok(json!({
        "population":case.population,"length":case.length,"seed":case.seed,"prime":prime,"backend":name,
        "samples":SAMPLES,"batch_limit":BATCH,"generations":STEPS,"elapsed_ns":elapsed_ns,"setup_ns":setup_ns,
        "prime_ns":prime_ns,"init_ns":init_ns,"timings":times,"host_ns":host_ns,"other_ns":other_ns,
        "requests":counts.requests,"hits":counts.hits,"submitted":counts.submitted,"failed":counts.failed,
        "inherited":counts.inherited,"batches":counts.batches,"entries_before":primed,"entries_after":entries,
        "gpu":{"device":device,"groups":GROUPS,"limit":LIMIT,"peak":gpu.peak,"dispatches":gpu.count,
               "overlap_ns":gpu.overlap,"pairs":gpu.pairs},
        "memory":{"initial":initial,"before":before,"after":after,"released":released,"empty":empty},
        "trace":trace
    }))
}

pub fn run() -> Result<(), String> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [name, device, population, length, prime, seed] = args.as_slice() else {
        return Err(
            "Expected backend device population minimum_length prime_generations seed".into(),
        );
    };
    let parse = |s: &str| s.parse::<usize>().map_err(|e| e.to_string());
    let case = Case {
        population: parse(population)?,
        length: parse(length)?,
        seed: parse(seed)? as u64,
    };
    let prime = parse(prime)?;
    if !matches!(case.population, 32 | 128 | 512)
        || !matches!(case.length, 6 | 16)
        || !matches!(prime, 0 | 3 | 6)
        || case.seed > 5
    {
        return Err("Outside fixed profile matrix".into());
    }
    println!("{}", trial(case, prime, name, parse(device)? as u64)?);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn complete_search_profiles_preserve_all_scores_and_history() {
        let case = Case {
            population: 32,
            length: 6,
            seed: 1,
        };
        let cold = trial(case, 0, "cpu_2", 0).unwrap();
        for prime in [3, 6] {
            let r = trial(case, prime, "cpu_8", 0).unwrap();
            assert_eq!(cold["trace"], r["trace"]);
            assert_eq!(
                cold["timings"]["score_digest"],
                r["timings"]["score_digest"]
            );
            assert_eq!(r["requests"], 224);
            assert!(r["timings"]["survival_ns"].as_u64().unwrap() > 0);
            assert_eq!(r["timings"]["backend_ns"] == 0, prime == 6);
        }
    }
}
