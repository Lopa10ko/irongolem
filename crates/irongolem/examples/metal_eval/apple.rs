use super::arithmetic::{objective, operations, optimizer};
use irongolem::golem::dag::{ConvertedGraph, ConvertedNode};
use irongolem::golem::optimisers::{
    metal::{devices, MetalEvaluator, RegressionData},
    CpuEvaluator, EvaluationRequest, MultiObjectiveBatch, MultiObjectiveCache,
    MultiObjectiveEvaluator, MultiObjectiveResult, ObjectiveEvaluate, OptHistory,
};
use serde_json::{json, Value};
use std::collections::HashMap;

mod benchmark;
mod overlap;
const GROUPS: [usize; 4] = [1, 4, 16, 64];

pub fn run() -> Result<(), String> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args == ["--list"] {
        println!("{}", json!(devices()));
        return Ok(());
    }
    let [mode, device, registry_id, memory, limit] = args.as_slice() else {
        return Err(
            "Supply --list, --verify or --benchmark (optional -optimized or -async suffix) with --device ID --memory-bytes LIMIT".into(),
        );
    };
    if device != "--device" || memory != "--memory-bytes" {
        return Err("Expected --device ID --memory-bytes LIMIT".into());
    }
    let id = registry_id.parse().map_err(|_| "Invalid registry ID")?;
    let limit = limit.parse().map_err(|_| "Invalid byte limit")?;
    if matches!(mode.as_str(), "--verify-async" | "--benchmark-async") {
        println!("{}", overlap::run(mode, id, limit)?);
        return Ok(());
    }
    let optimized = mode.ends_with("-optimized");
    let mode = mode.strip_suffix("-optimized").unwrap_or(mode);
    if !matches!(mode, "--verify" | "--benchmark") {
        return Err("Unknown Metal evaluation mode".into());
    }
    let mut gpu = MetalEvaluator::new(id, limit)?;
    let checked = verify(&mut gpu, limit)?;
    let mut report = json!({"device":gpu.device(),"memory_limit":limit,"verification":checked});
    let mut variants = Vec::new();
    if optimized {
        for groups in GROUPS {
            let mut candidate = MetalEvaluator::optimized(id, limit, groups)?;
            let mut checks = verify(&mut candidate, limit)?;
            if mode == "--verify" {
                checks["batch"] = benchmark::verify_batch(&mut candidate, Some(groups))?;
                checks["stream"] = verify_stream(id, limit, groups)?;
            }
            report["optimized"][groups.to_string()] = checks;
            variants.push(candidate);
        }
    }
    if mode == "--benchmark" {
        report["benchmark"] = benchmark::measure(&mut gpu, &mut variants)?;
    } else {
        report["full_batch_check"] = benchmark::verify_batch(&mut gpu, None)?;
    }
    println!("{report}");
    Ok(())
}

fn verify_stream(id: u64, limit: u64, groups: usize) -> Result<Value, String> {
    let budget = limit.min(65536);
    let mut gpu = MetalEvaluator::optimized(id, budget, groups)?;
    let names = objective().metric_names();
    let chains = (1..=32)
        .map(|size| {
            graph(
                size,
                &vec!["negate"; size],
                (1..size).map(|i| (i - 1, i)).collect(),
            )
        })
        .collect::<Vec<_>>();
    let mut samples = (0..262_146)
        .map(|i| [(i % 9) as f32 * 0.25 - 1., 0.5])
        .collect::<Vec<_>>();
    samples.push([0., 64.]);
    let data = RegressionData::new(samples)?;
    let cpu = data.evaluate_cpu(&CpuEvaluator::new(2)?, batch(&chains, &names))?;
    if gpu.evaluate(&data, batch(&chains, &names)).is_ok() || gpu.last_dispatch().is_some() {
        return Err("Oversized single dispatch accepted".into());
    }
    let actual = gpu.evaluate_streaming(data.samples().chunks(65537), batch(&chains, &names))?;
    let error = compare(&cpu, &actual)?;
    let stats = gpu.last_dispatch().ok_or("Missing streaming stats")?;
    if stats.allocated_bytes > budget || stats.tiles < 2 || stats.buffer_reuses + 1 != stats.tiles {
        return Err(format!("Unexpected streaming allocation: {stats:?}"));
    }
    let bad = [[f32::NAN, 0.]];
    if gpu
        .evaluate_streaming([&data.samples()[..3], &bad[..]], batch(&chains, &names))
        .is_ok()
        || gpu.last_dispatch().is_some()
    {
        return Err("Incomplete stream produced scores".into());
    }
    Ok(
        json!({"rows":data.samples().len(),"graphs":chains.len(),"max_abs_loss_error":error,
        "late_failure_rejected":true,"memory_limit":budget,"stats":stats}),
    )
}

fn graph(id: usize, ops: &[&str], edges: Vec<(usize, usize)>) -> EvaluationRequest {
    EvaluationRequest {
        id,
        graph: ConvertedGraph {
            nodes: ops
                .iter()
                .map(|name| ConvertedNode {
                    name: name.to_string(),
                    params: Default::default(),
                })
                .collect(),
            edges,
        },
    }
}

fn batch<'a>(requests: &'a [EvaluationRequest], names: &'a [String]) -> MultiObjectiveBatch<'a> {
    MultiObjectiveBatch {
        requests,
        metric_names: names,
        quality_count: 1,
    }
}

fn close(a: &[f64], b: &[f64]) -> bool {
    a.len() == 2 && b.len() == 2 && a[1] == b[1] && (a[0] - b[0]).abs() <= 1e-5 + 1e-5 * a[0].abs()
}

fn compare(cpu: &[MultiObjectiveResult], gpu: &[MultiObjectiveResult]) -> Result<f64, String> {
    if cpu.len() != gpu.len() {
        return Err("Row count mismatch".into());
    }
    let mut max_error = 0f64;
    for (a, b) in cpu.iter().zip(gpu) {
        let expected = a.fitness.as_ref().map_err(Clone::clone)?;
        let actual = b.fitness.as_ref().map_err(Clone::clone)?;
        if a.id != b.id || !close(expected, actual) {
            return Err(format!(
                "Mismatch at {} and {}: {expected:?} vs {actual:?}",
                a.id, b.id
            ));
        }
        max_error = max_error.max((expected[0] - actual[0]).abs());
    }
    Ok(max_error)
}

fn check_history(cpu: &OptHistory, gpu: &OptHistory) -> Result<(), String> {
    if cpu.generations.len() != 8
        || gpu.generations.len() != 8
        || cpu.archive_history.len() != 8
        || gpu.archive_history.len() != 8
    {
        return Err("Expected initial population, six generations and final choices".into());
    }
    let mut ids = HashMap::new();
    for (i, (a, b)) in cpu.generations.iter().zip(&gpu.generations).enumerate() {
        if a.individuals.len() != b.individuals.len() {
            return Err(format!("Population length changed at {i}"));
        }
        for (x, y) in a.individuals.iter().zip(&b.individuals) {
            if operations(&x.graph) != operations(&y.graph)
                || x.native_generation != y.native_generation
                || !close(&x.fitness.values(), &y.fitness.values())
            {
                return Err(format!("Survivor changed at generation {i}"));
            }
            ids.insert(&x.uid, &y.uid);
        }
        let archive = cpu.archive_history[i]
            .iter()
            .map(|uid| ids.get(uid).copied())
            .collect::<Option<Vec<_>>>();
        if archive != Some(gpu.archive_history[i].iter().collect()) {
            return Err(format!("Archive order changed at generation {i}"));
        }
    }
    Ok(())
}

fn verify(gpu: &mut MetalEvaluator, limit: u64) -> Result<Value, String> {
    let obj = objective();
    let names = obj.metric_names();
    let data = RegressionData::new(
        (-2..=2)
            .map(|x| [x as f32, (2 * x * x + 1) as f32])
            .collect(),
    )?;
    let reqs = [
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
        graph(83, &["square", "double", "increment"], vec![(0, 1), (1, 2)]),
    ];
    if MetalEvaluator::new(u64::MAX, limit).is_ok() {
        return Err("Unknown device accepted".into());
    }
    let mut tiny = MetalEvaluator::new(gpu.device().registry_id, 1)?;
    let memory_error = tiny
        .evaluate(&data, batch(&reqs, &names))
        .err()
        .ok_or("Oversized batch accepted")?;
    if !memory_error.contains("memory limit") || tiny.last_dispatch().is_some() {
        return Err("Memory check failed".into());
    }
    let pool = CpuEvaluator::new(2)?;
    let cpu = data.evaluate_cpu(&pool, batch(&reqs, &names))?;
    let result = gpu.evaluate(&data, batch(&reqs, &names))?;
    let error = compare(&cpu, &result)?;
    let stats = gpu.last_dispatch().ok_or("Missing completed dispatch")?;
    if stats.gpu_ns == 0 || stats.allocated_bytes > limit {
        return Err("Missing GPU time or memory limit exceeded".into());
    }
    let mixed = [
        graph(3, &["square"], vec![]),
        graph(9, &["identity"], vec![]),
    ];
    let large = RegressionData::new(vec![[1e12, 0.]])?;
    let rows = gpu.evaluate(&large, batch(&mixed, &names))?;
    if rows[0].fitness.is_ok() || rows[1].fitness.is_err() {
        return Err("An overflow must invalidate just its own row".into());
    }
    let mut native = optimizer(&obj);
    native
        .optimise_individuals(&ObjectiveEvaluate::new(obj.clone()))
        .map_err(|e| e.to_string())?;
    let scope = ("2x²+1", "f32", gpu.device().registry_id);
    let mut cache = MultiObjectiveCache::new(scope, &obj)?;
    let mut work = Vec::new();
    for restart in 1..=2 {
        let mut opt = optimizer(&obj);
        let mut eval = MultiObjectiveEvaluator::external(&obj, 4, |b| {
            let expected = data.evaluate_cpu(&pool, batch(b.requests, b.metric_names))?;
            let actual = gpu.evaluate(&data, b)?;
            compare(&expected, &actual)?;
            Ok(actual)
        })?
        .with_cache(&mut cache, &scope, restart)?;
        opt.optimise_batched(&mut eval).map_err(|e| e.to_string())?;
        check_history(native.history().unwrap(), opt.history().unwrap())?;
        let counts = eval.counts();
        if counts.requests != 42
            || counts.failed != 0
            || counts.submitted != if restart == 1 { 42 } else { 0 }
        {
            return Err(format!("Unexpected restart work: {counts:?}"));
        }
        work.push(
            json!({"submitted":counts.submitted,"hits":counts.hits,"dispatches":counts.batches}),
        );
    }
    Ok(
        json!({"device_rejected":true,"memory_rejection":memory_error,"isolated_overflow":true,
        "max_branch_loss_error":error,"branch_dispatch":stats,
        "history_snapshots_checked_per_run":8,"restarts":work}),
    )
}
