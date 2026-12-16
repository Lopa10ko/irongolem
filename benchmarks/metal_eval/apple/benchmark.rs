use std::time::Instant;

use super::{
    batch, compare, graph, objective, CpuEvaluator, EvaluationRequest, MetalEvaluator,
    RegressionData,
};
use serde_json::{json, Value};

pub(super) const SAMPLES: usize = 16_384;
pub(super) const GRAPHS: usize = 256;
pub(super) const WARMUPS: usize = 2;
pub(super) const ROUNDS: usize = 10;
const BACKENDS: [&str; 7] = [
    "cpu_2",
    "cpu_8",
    "metal",
    "optimized_1",
    "optimized_4",
    "optimized_16",
    "optimized_64",
];

// Four independent operation choices encoded by the eight bits of the ID.
// The two branches share a primary node. Alternate the merge and chain depth.
pub(super) fn requests() -> Vec<EvaluationRequest> {
    let unary = ["double", "increment", "half", "negate"];
    (0..GRAPHS)
        .map(|i| {
            let merge = ["add", "subtract", "multiply"][i % 3];
            let mut ops = vec![
                "square",
                unary[i & 3],
                unary[(i >> 2) & 3],
                merge,
                unary[(i >> 4) & 3],
                unary[(i >> 6) & 3],
            ];
            let mut edges = vec![(0, 1), (0, 2), (1, 3), (2, 3), (3, 4), (4, 5)];
            if i % 2 == 1 {
                ops.push("square");
                edges.push((5, 6));
            }
            graph(i, &ops, edges)
        })
        .collect()
}

pub(super) fn dataset() -> Result<RegressionData, String> {
    RegressionData::new(
        (0..SAMPLES)
            .map(|i| {
                let x = 2. * i as f32 / SAMPLES as f32 - 1.;
                [x, 2. * x * x + 1.]
            })
            .collect(),
    )
}

/// Check the full workload independently of the timed rounds.
pub(super) fn verify_batch(
    gpu: &mut MetalEvaluator,
    groups: Option<usize>,
) -> Result<Value, String> {
    let data = dataset()?;
    let inputs = requests();
    let names = objective().metric_names();
    let cpu = data.evaluate_cpu(&CpuEvaluator::new(2)?, batch(&inputs, &names))?;
    let actual = gpu.evaluate(&data, batch(&inputs, &names))?;
    let error = compare(&cpu, &actual)?;
    let stats = gpu.last_dispatch().ok_or("Missing full-batch dispatch")?;
    let id = gpu.device().registry_id;
    let limit = stats.allocated_bytes - 1;
    let mut smaller = match groups {
        Some(n) => MetalEvaluator::optimized(id, limit, n)?,
        None => MetalEvaluator::new(id, limit)?,
    };
    let rejection = smaller
        .evaluate(&data, batch(&inputs, &names))
        .err()
        .ok_or("Allocation accepted with insufficient budget")?;
    if !rejection.contains("memory limit") || smaller.last_dispatch().is_some() {
        return Err("Memory boundary check failed".into());
    }
    let mut max_fraction = 0f64;
    for (a, b) in cpu.iter().zip(&actual) {
        let loss = a.fitness.as_ref().map_err(Clone::clone)?[0];
        let other = b.fitness.as_ref().map_err(Clone::clone)?[0];
        max_fraction = max_fraction.max((loss - other).abs() / (1e-5 + 1e-5 * loss.abs()));
    }
    Ok(
        json!({"checked":actual.len(),"max_abs_loss_error":error,"max_tolerance_fraction":max_fraction,
        "allocated_bytes":stats.allocated_bytes,"scratch_bytes":stats.scratch_bytes,"one_byte_short_rejection":rejection}),
    )
}

pub(super) fn measure(
    gpu: &mut MetalEvaluator,
    variants: &mut [MetalEvaluator],
) -> Result<Value, String> {
    if cfg!(debug_assertions) {
        return Err("Run the benchmark in release mode".into());
    }
    let inputs = requests();
    let data = dataset()?;
    let names = objective().metric_names();
    let pools = [CpuEvaluator::new(2)?, CpuEvaluator::new(8)?];
    let mut runs = Vec::new();
    let arms = 3 + variants.len();
    let mut rates = vec![Vec::new(); arms];
    let mut reference = None;
    for round in 0..WARMUPS + ROUNDS {
        for slot in 0..arms {
            let which = (round + slot) % arms;
            let timer = Instant::now();
            let request = batch(&inputs, &names);
            let results = match which {
                0 | 1 => data.evaluate_cpu(&pools[which], request)?,
                2 => gpu.evaluate(&data, request)?,
                _ => variants[which - 3].evaluate(&data, request)?,
            };
            let elapsed = timer.elapsed().as_nanos() as u64;
            if results.len() != GRAPHS
                || results
                    .iter()
                    .zip(&inputs)
                    .any(|(r, q)| r.id != q.id || r.fitness.is_err())
            {
                return Err(format!("Invalid scores at round {round} backend {which}"));
            }
            let expected = reference.get_or_insert_with(|| {
                results
                    .iter()
                    .map(|r| super::MultiObjectiveResult {
                        id: r.id,
                        fitness: r.fitness.clone(),
                    })
                    .collect::<Vec<_>>()
            });
            let error = compare(expected, &results)?;
            let rate = GRAPHS as f64 * 1e9 / elapsed as f64;
            if round >= WARMUPS {
                rates[which].push(rate);
            }
            let mut record = json!({
                "round":round, "warmup":round<WARMUPS, "order":slot, "backend":BACKENDS[which],
                "elapsed_ns":elapsed,"graphs_per_second":rate,"successful":results.len(),
                "max_abs_loss_error":error
            });
            if which >= 2 {
                let selected = if which == 2 {
                    &*gpu
                } else {
                    &variants[which - 3]
                };
                let stats = selected.last_dispatch().ok_or("Missing Metal dispatch")?;
                if stats.gpu_ns == 0 {
                    return Err("GPU timestamps unavailable".into());
                }
                record["metal"] = json!(stats);
            }
            runs.push(record);
        }
    }
    let mut summary = json!({});
    for (backend, mut samples) in BACKENDS.into_iter().zip(rates) {
        samples.sort_by(f64::total_cmp);
        let mean = samples.iter().sum::<f64>() / ROUNDS as f64;
        let median = (samples[ROUNDS / 2 - 1] + samples[ROUNDS / 2]) / 2.;
        summary[backend] = json!({"mean_graphs_s":mean,"median_graphs_s":median});
    }
    Ok(json!({
        "graphs":GRAPHS,"samples":SAMPLES,"precision":"f32","cache":false,
        "workload":"arithmetic-dag-v1","warmups":WARMUPS,"measured_rounds":ROUNDS,
        "release":true,"summary":summary,"observations":runs
    }))
}
