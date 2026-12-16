use super::benchmark::{dataset, requests, GRAPHS};
use super::{
    batch, check_history, compare, devices, graph, objective, optimizer, CpuEvaluator,
    MetalEvaluator, MultiObjectiveCache, MultiObjectiveEvaluator, MultiObjectiveResult,
    ObjectiveEvaluate, RegressionData, GROUPS,
};
use irongolem::golem::optimisers::{metal::MetalPipeline, AsyncBatchEvaluator};
use serde_json::{json, Value};

pub(super) fn run(mode: &str, id: u64, limit: u64) -> Result<Value, String> {
    let device = devices()
        .into_iter()
        .find(|d| d.registry_id == id)
        .ok_or("Unknown Metal device")?;
    let data = dataset()?;
    let mut report = json!({"device":device,"memory_limit":limit});
    for groups in GROUPS {
        report["verification"][groups.to_string()] = verify(id, limit, groups, &data)?;
    }
    if mode == "--benchmark-async" {
        report["benchmark"] = measure(id, limit, &data)?;
    }
    Ok(report)
}

fn identical(a: &[MultiObjectiveResult], b: &[MultiObjectiveResult]) -> Result<(), String> {
    if compare(a, b)? != 0. {
        return Err("Asynchronous scores differ from synchronous Metal".into());
    }
    Ok(())
}

fn verify(id: u64, limit: u64, groups: usize, data: &RegressionData) -> Result<Value, String> {
    let obj = objective();
    let names = obj.metric_names();
    let cpu = CpuEvaluator::new(2)?;
    let inputs = requests();
    let mut changed = requests();
    changed.reverse();
    for r in &mut changed {
        r.id += GRAPHS;
        r.graph.nodes[0].name = "negate".into();
    }
    let expected = data.evaluate_cpu(&cpu, batch(&inputs, &names))?;
    let other = data.evaluate_cpu(&cpu, batch(&changed, &names))?;
    let mut sync = MetalEvaluator::optimized(id, limit, groups)?;
    let control = sync.evaluate(data, batch(&inputs, &names))?;
    let slot = sync.last_dispatch().unwrap().allocated_bytes;
    drop(sync);
    if 2 * slot > limit {
        return Err("Budget too small for two submissions".into());
    }

    let mut short = MetalPipeline::new(id, 2 * slot - 1, groups, data)?;
    let rejection = short
        .submit(batch(&inputs, &names))
        .err()
        .ok_or("Accepted a short budget")?;
    if !rejection.contains("memory limit") || short.pending() != 0 || short.allocated_bytes() != 0 {
        return Err("Unexpected memory rejection".into());
    }
    drop(short);
    let mut queue = MetalPipeline::new(id, 2 * slot, groups, data)?;
    if queue.collect().is_ok() || queue.submit(batch(&[], &names)).is_ok() {
        return Err("Accepted empty work".into());
    }
    queue.submit(batch(&inputs, &names))?;
    let invalid = [graph(1, &["unknown"], vec![])];
    if queue.submit(batch(&invalid, &names)).is_ok() || queue.pending() != 1 {
        return Err("Invalid batch disturbed earlier submission".into());
    }
    queue.submit(batch(&changed, &names))?;
    let peak = queue.allocated_bytes();
    if peak != 2 * slot || queue.submit(batch(&inputs, &names)).is_ok() || queue.pending() != 2 {
        return Err("Queue capacity check failed".into());
    }
    let first = queue.collect()?;
    let timing = queue.last_completion().unwrap();
    identical(&control, &first)?;
    let error = compare(&expected, &first)?;
    queue.submit(batch(&inputs[..7], &names))?;
    let second = queue.collect()?;
    let other_error = compare(&other, &second)?;
    identical(&first[..7], &queue.collect()?)?;
    if queue.pending() != 0
        || queue.allocated_bytes() != peak
        || queue.last_completion().unwrap().dispatch.buffer_reuses != 1
    {
        return Err("Buffer reuse failed".into());
    }
    drop(queue);
    let uneven = RegressionData::new((0..513).map(|i| [i as f32 / 512., 1.]).collect())?;
    let branch = [
        graph(
            51,
            &["subtract", "increment", "double", "square"],
            vec![(3, 1), (3, 2), (2, 0), (1, 0)],
        ),
        graph(
            17,
            &["subtract", "increment", "double", "square"],
            vec![(3, 1), (3, 2), (1, 0), (2, 0)],
        ),
    ];
    let mut queue = MetalPipeline::new(id, limit, groups, &uneven)?;
    queue.submit(batch(&branch, &names))?;
    compare(
        &uneven.evaluate_cpu(&cpu, batch(&branch, &names))?,
        &queue.collect()?,
    )?;
    drop(queue);
    let large = RegressionData::new(vec![[1e12, 0.]])?;
    let mixed = [
        graph(0, &["square"], vec![]),
        graph(1, &["identity"], vec![]),
    ];
    let mut queue = MetalPipeline::new(id, limit, groups, &large)?;
    queue.submit(batch(&mixed, &names))?;
    let rows = queue.collect()?;
    if rows[0].fitness.is_ok() || rows[1].fitness.is_err() {
        return Err("Overflow affected a neighbor".into());
    }
    queue.submit(batch(&mixed, &names))?;
    drop(queue);

    let tiny = RegressionData::new(
        (-2..=2)
            .map(|x| [x as f32, (2 * x * x + 1) as f32])
            .collect(),
    )?;
    let mut native = optimizer(&obj);
    native
        .optimise_individuals(&ObjectiveEvaluate::new(obj.clone()))
        .map_err(|e| e.to_string())?;
    let mut queue = MetalPipeline::new(id, limit, groups, &tiny)?;
    let scope = ("2x²+1", "f32", id, groups);
    let mut cache = MultiObjectiveCache::new(scope, &obj)?;
    let mut restarts = Vec::new();
    for restart in 1..=2 {
        let mut opt = optimizer(&obj);
        let mut eval = MultiObjectiveEvaluator::asynchronous(&obj, 4, &mut queue)?
            .with_cache(&mut cache, &scope, restart)?;
        opt.optimise_batched(&mut eval).map_err(|e| e.to_string())?;
        check_history(native.history().unwrap(), opt.history().unwrap())?;
        let n = eval.counts();
        drop(eval);
        let cold = restart == 1;
        if queue.pending() != 0
            || n.failed != 0
            || n.requests != 42
            || n.submitted != if cold { 42 } else { 0 }
            || n.hits + n.submitted != 42
            || n.batches != if cold { 14 } else { 0 }
        {
            return Err(format!("Unexpected async search work {n:?}"));
        }
        restarts.push(json!({"submitted":n.submitted,"hits":n.hits,"dispatches":n.batches}));
    }
    Ok(
        json!({"checked":first.len()+second.len()+7, "timing":timing, "max_abs_loss_error":error.max(other_error),
        "exact_sync_match":true, "two_buffers_bytes":peak,"one_byte_short_rejection":rejection,
        "queue_checks":true,"odd_samples":513,"overflow_isolated":true,"history_snapshots":8,"restarts":restarts}),
    )
}

const BATCHES: usize = 8;
const ARMS: [&str; 10] = [
    "cpu_2", "cpu_8", "sync_1", "async_1", "sync_4", "async_4", "sync_16", "async_16", "sync_64",
    "async_64",
];

fn measure(id: u64, limit: u64, data: &RegressionData) -> Result<Value, String> {
    use super::benchmark::{ROUNDS, SAMPLES, WARMUPS};
    use std::time::Instant;

    if cfg!(debug_assertions) {
        return Err("Run the benchmark in release mode".into());
    }
    let inputs = (0..BATCHES)
        .map(|i| {
            let mut rows = requests();
            for row in &mut rows {
                row.id += GRAPHS * i;
            }
            rows
        })
        .collect::<Vec<_>>();
    let names = objective().metric_names();
    let cpu = [CpuEvaluator::new(2)?, CpuEvaluator::new(8)?];
    let mut sync = Vec::new();
    let mut queues = Vec::new();
    for groups in GROUPS {
        sync.push(MetalEvaluator::optimized(id, limit, groups)?);
        queues.push(MetalPipeline::new(id, limit, groups, data)?);
    }
    let mut reference: Option<Vec<Vec<MultiObjectiveResult>>> = None;
    let mut observations = Vec::new();
    let mut rates = vec![Vec::new(); ARMS.len()];
    let work = GRAPHS * BATCHES;
    for round in 0..WARMUPS + ROUNDS {
        for order in 0..ARMS.len() {
            let arm = (round + order) % ARMS.len();
            let mut rows = Vec::with_capacity(BATCHES);
            let mut stats = Vec::with_capacity(BATCHES);
            let mut windows = Vec::with_capacity(BATCHES);
            let timer = Instant::now();
            if arm < 2 {
                for requests in &inputs {
                    rows.push(data.evaluate_cpu(&cpu[arm], batch(requests, &names))?);
                }
            } else if arm % 2 == 0 {
                let gpu = &mut sync[(arm - 2) / 2];
                for requests in &inputs {
                    rows.push(gpu.evaluate(data, batch(requests, &names))?);
                    stats.push(gpu.last_dispatch().ok_or("Missing synchronous dispatch")?);
                }
            } else {
                let queue = &mut queues[(arm - 2) / 2];
                // Fill both slots, then retire one before submitting more.
                for (i, input) in inputs.iter().map(Some).chain([None]).enumerate() {
                    if let Some(input) = input {
                        queue.submit(batch(input, &names))?;
                    }
                    if i > 0 {
                        rows.push(queue.collect()?);
                        let timing = queue.last_completion().ok_or("Missing completion")?;
                        stats.push(timing.dispatch);
                        windows.push([
                            timing.prep_start_ns,
                            timing.prep_end_ns,
                            timing.gpu_start_ns,
                            timing.gpu_end_ns,
                            timing.collected_ns,
                        ]);
                    }
                }
            }
            let elapsed = timer.elapsed().as_nanos() as u64;
            // Each arm starts with empty data buffers and retains them within
            // this round. Idle backends keep only their compiled pipelines.
            let mut peak = 0;
            if arm >= 2 {
                let index = (arm - 2) / 2;
                if arm % 2 == 0 {
                    peak = stats.iter().map(|s| s.allocated_bytes).max().unwrap();
                    sync[index].release_buffer();
                } else {
                    let queue = &mut queues[index];
                    if queue.pending() != 0 {
                        return Err("Undrained queue".into());
                    }
                    peak = queue.allocated_bytes();
                    queue.release_idle_buffers();
                }
                if peak > limit || stats.len() != BATCHES || stats.iter().any(|s| s.gpu_ns == 0) {
                    return Err("Invalid GPU work or memory".into());
                }
            }
            if rows.len() != BATCHES
                || rows.iter().zip(&inputs).any(|(out, req)| {
                    out.len() != GRAPHS
                        || out
                            .iter()
                            .zip(req)
                            .any(|(v, r)| v.id != r.id || v.fitness.is_err())
                })
            {
                return Err("Missing or invalid workload rows".into());
            }
            let mut error = 0f64;
            if let Some(expected) = &reference {
                for (control, r) in expected.iter().zip(&rows) {
                    error = error.max(compare(control, r)?);
                }
            } else {
                reference = Some(rows);
            }
            let rate = work as f64 * 1e9 / elapsed as f64;
            if round >= WARMUPS {
                rates[arm].push(rate);
            }
            let mut record = json!({"round":round,"order":order,"warmup":round<WARMUPS,
                "backend":ARMS[arm],"elapsed_ns":elapsed,"graphs_per_second":rate,
                "successful":work,"max_abs_loss_error":error});
            if arm >= 2 {
                let mut overlap = 0u64;
                for (i, w) in windows.iter().enumerate() {
                    let [start, end, gpu_start, gpu_end, collected] = *w;
                    if !(start < end
                        && end <= gpu_start
                        && gpu_start < gpu_end
                        && gpu_end <= collected)
                    {
                        return Err(format!("Invalid GPU clock alignment {w:?}"));
                    }
                    if i > 0 {
                        let prev = windows[i - 1];
                        overlap += end.min(prev[3]).saturating_sub(start.max(prev[2]));
                    }
                }
                record["metal"] = json!({
                    "peak_bytes":peak,"input_bytes":stats.iter().map(|s|s.input_bytes).sum::<u64>(),
                    "output_bytes":stats.iter().map(|s|s.output_bytes).sum::<u64>(),
                    "reuses":stats.iter().map(|s|s.buffer_reuses).sum::<usize>(),
                    "gpu_ns":stats.iter().map(|s|s.gpu_ns).sum::<u64>(),
                    "windows_ns":windows,"overlap_ns":overlap
                });
            }
            observations.push(record);
        }
    }
    let mut summary = json!({});
    for (name, mut samples) in ARMS.into_iter().zip(rates) {
        samples.sort_by(f64::total_cmp);
        let mean = samples.iter().sum::<f64>() / ROUNDS as f64;
        let median = (samples[ROUNDS / 2 - 1] + samples[ROUNDS / 2]) / 2.;
        summary[name] = json!({"mean_graphs_s":mean,"median_graphs_s":median});
    }
    Ok(
        json!({"workload":"arithmetic-dag-v1","precision":"f32","cache":false,"release":true,
        "graphs":GRAPHS,"samples":SAMPLES,"batches":BATCHES,"warmups":WARMUPS,
        "measured_rounds":ROUNDS,"summary":summary,"observations":observations}),
    )
}
