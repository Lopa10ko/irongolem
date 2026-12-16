use std::fs;
use std::path::Path;
use std::process::Command;
use std::time::Instant;

use irongolem::golem::dag::{
    ConvertedGraph, ConvertedNode, Graph, LinkedGraphNode, NodeContent, ReconnectType,
};
use irongolem::golem::optimisers::genetic::{
    evaluate_sequential, optimise_bounded, SearchConfig, StopReason,
};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};

use super::Cli;

pub(super) const SCHEMA: &str = "irongolem.bench.core.v1";
const FIXTURE: &str = "benchmarks/001-core-graph-search/data/core_graph_search.json";

#[derive(Deserialize)]
struct Fixture {
    reference: Reference,
    operations: Vec<String>,
    target_operation: String,
    starting_graphs: Vec<StartingGraph>,
    edits: Vec<Edit>,
    expected_initial_best: Best,
    expected_trace_best: Best,
}

#[derive(Deserialize)]
struct Reference {
    revision: String,
}

#[derive(Deserialize)]
struct StartingGraph {
    label: String,
    #[serde(flatten)]
    graph: ConvertedGraph,
    fitness: f64,
}

#[derive(Deserialize)]
struct Edit {
    label: String,
    input: String,
    node: usize,
    #[serde(flatten)]
    operation: EditOperation,
    expected: GraphOutcome,
}

#[derive(Deserialize)]
#[serde(tag = "operation", rename_all = "snake_case")]
enum EditOperation {
    UpdateNode { replacement: ConvertedNode },
    DeleteNode { reconnect: String },
}

#[derive(Debug, Deserialize, PartialEq)]
struct Best {
    label: String,
    fitness: f64,
}

#[derive(Debug, Deserialize, Serialize, PartialEq)]
struct GraphOutcome {
    #[serde(flatten)]
    graph: ConvertedGraph,
    fitness: f64,
    valid: bool,
}

#[derive(Deserialize, Serialize, PartialEq)]
struct TraceObservation {
    label: String,
    #[serde(flatten)]
    outcome: GraphOutcome,
}

#[derive(Deserialize, Serialize, PartialEq)]
struct Controls {
    fixture_fingerprint: String,
    fixture_reference: String,
    pop_size: usize,
    n_jobs: i32,
    generations: Option<usize>,
    max_evaluations: Option<usize>,
    operations: Vec<String>,
    target_operation: String,
}

#[derive(Deserialize, Serialize)]
struct Config {
    #[serde(flatten)]
    controls: Controls,
    policy: String,
}

#[derive(Deserialize, Serialize)]
struct Trial {
    seed: u64,
    attempted: usize,
    successful: usize,
    failed: usize,
    reused: usize,
    evolution_steps: usize,
    best_fitness: Option<f64>,
    stop_reason: String,
    objective_calls: usize,
    wall_seconds: f64,
    evaluator_seconds: f64,
    error: Option<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    observed: Vec<TraceObservation>,
}

#[derive(Deserialize, Serialize)]
pub(super) struct Report {
    schema: String,
    mode: String,
    implementation: String,
    environment: Value,
    config: Config,
    trials: Vec<Trial>,
}

fn command(root: &Path, program: &str, args: &[&str]) -> Result<String, String> {
    let result = Command::new(program)
        .args(args)
        .current_dir(root)
        .output()
        .map_err(|err| format!("{program}: {err}"))?;
    if !result.status.success() {
        return Err(format!(
            "{program} failed: {}",
            String::from_utf8_lossy(&result.stderr)
        ));
    }
    Ok(String::from_utf8_lossy(&result.stdout).trim().to_owned())
}

fn score(graph: &ConvertedGraph, target: &str) -> f64 {
    graph
        .nodes
        .iter()
        .filter(|node| node.name != target)
        .count() as f64
}

fn observe(
    original: &ConvertedGraph,
    edit: Option<&Edit>,
    target: &str,
    evaluator_seconds: &mut f64,
) -> Result<GraphOutcome, String> {
    let mut graph = original.to_dag()?;
    if let Some(edit) = edit {
        let nodes = graph.nodes();
        let node = nodes
            .get(edit.node)
            .ok_or("Trace edit references a missing node")?;
        match &edit.operation {
            EditOperation::UpdateNode { replacement } => {
                let replacement = LinkedGraphNode::new(NodeContent::with_params(
                    replacement.name.clone(),
                    replacement.params.clone(),
                ));
                graph.update_node(node, &replacement);
            }
            EditOperation::DeleteNode { reconnect } if reconnect == "single" => {
                graph.delete_node(node, ReconnectType::Single);
            }
            EditOperation::DeleteNode { reconnect } => {
                return Err(format!("Unsupported trace reconnection {reconnect}"));
            }
        }
    }
    let mut graph = ConvertedGraph::from_graph(&graph)?;
    graph.edges.sort_unstable();
    let valid = graph.to_dag().is_ok();
    let start = Instant::now();
    let fitness = score(&graph, target);
    *evaluator_seconds += start.elapsed().as_secs_f64();
    Ok(GraphOutcome {
        graph,
        fitness,
        valid,
    })
}

fn best_trace(observations: &[TraceObservation]) -> Result<Best, String> {
    let best = observations
        .iter()
        .filter(|case| case.outcome.valid)
        .min_by(|a, b| a.outcome.fitness.total_cmp(&b.outcome.fitness))
        .ok_or("Trace contains no valid graph")?;
    Ok(Best {
        label: best.label.clone(),
        fitness: best.outcome.fitness,
    })
}

fn run_trace(fixture: &Fixture, seed: u64) -> Result<Trial, String> {
    let started = Instant::now();
    let mut observed = Vec::new();
    let mut evaluator_seconds = 0.0;
    for case in &fixture.starting_graphs {
        let outcome = observe(
            &case.graph,
            None,
            &fixture.target_operation,
            &mut evaluator_seconds,
        )?;
        let mut expected = case.graph.clone();
        expected.edges.sort_unstable();
        if outcome.graph != expected || outcome.fitness != case.fitness || !outcome.valid {
            return Err(format!("Rust trace differs for {}", case.label));
        }
        observed.push(TraceObservation {
            label: case.label.clone(),
            outcome,
        });
    }
    if best_trace(&observed)? != fixture.expected_initial_best {
        return Err("Unexpected best starting graph".into());
    }
    for edit in &fixture.edits {
        let input = fixture
            .starting_graphs
            .iter()
            .find(|case| case.label == edit.input)
            .ok_or_else(|| format!("Unknown trace input {}", edit.input))?;
        let outcome = observe(
            &input.graph,
            Some(edit),
            &fixture.target_operation,
            &mut evaluator_seconds,
        )?;
        let mut expected_edges = edit.expected.graph.edges.clone();
        expected_edges.sort_unstable();
        if outcome.graph.nodes != edit.expected.graph.nodes
            || outcome.graph.edges != expected_edges
            || outcome.fitness != edit.expected.fitness
            || outcome.valid != edit.expected.valid
        {
            return Err(format!(
                "Rust trace differs for {}: {outcome:?}",
                edit.label
            ));
        }
        observed.push(TraceObservation {
            label: edit.label.clone(),
            outcome,
        });
    }
    let best = best_trace(&observed)?;
    if best != fixture.expected_trace_best {
        return Err("Rust trace did not find the expected best graph".into());
    }
    Ok(Trial {
        seed,
        attempted: observed.len(),
        successful: observed.len(),
        failed: 0,
        reused: 0,
        evolution_steps: 0,
        best_fitness: Some(best.fitness),
        stop_reason: "trace_complete".into(),
        objective_calls: observed.len(),
        wall_seconds: started.elapsed().as_secs_f64(),
        evaluator_seconds,
        error: None,
        observed,
    })
}

fn run_search(cli: &Cli, fixture: &Fixture, initial: &[ConvertedGraph], seed: u64) -> Trial {
    let config = SearchConfig {
        seed,
        max_generations: cli.generations,
        max_evaluations: cli.max_evaluations,
        operations: fixture.operations.clone(),
    };
    let mut objective_calls = 0;
    let mut evaluator_seconds = 0.0;
    let started = Instant::now();
    let report = optimise_bounded(
        initial,
        &config,
        |_| true,
        |batch| {
            evaluate_sequential(batch, |graph| {
                objective_calls += 1;
                let start = Instant::now();
                let fitness = score(graph, &fixture.target_operation);
                evaluator_seconds += start.elapsed().as_secs_f64();
                Ok(fitness)
            })
        },
    );
    let stop = match report.stop_reason {
        StopReason::NoValidInitialGraph => "no_valid_initial_graph",
        StopReason::EvaluationLimit => "evaluation_limit",
        StopReason::NoScoredParents => "no_scored_parents",
        StopReason::GenerationLimit => "generation_limit",
        StopReason::NoValidOffspring => "no_valid_offspring",
        StopReason::EvaluatorInterrupted => "evaluator_interrupted",
    };
    Trial {
        seed,
        attempted: report.counts.attempted,
        successful: report.counts.successful,
        failed: report.counts.failed,
        reused: report.counts.reused,
        evolution_steps: report.evolution_steps,
        best_fitness: report
            .best()
            .and_then(|best| best.fitness.as_ref().ok())
            .copied(),
        stop_reason: stop.into(),
        objective_calls,
        wall_seconds: started.elapsed().as_secs_f64(),
        evaluator_seconds,
        error: (objective_calls != report.counts.attempted)
            .then(|| "Budget accounting mismatch".into()),
        observed: Vec::new(),
    }
}

pub(super) fn run(cli: &Cli) -> Result<Report, String> {
    if cfg!(debug_assertions) {
        return Err("Build in release mode for the core comparison".into());
    }
    let root = Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .ok_or("Repository path is missing")?;
    let contents = fs::read_to_string(root.join(FIXTURE)).map_err(|err| err.to_string())?;
    let fixture: Fixture = serde_json::from_str(&contents).map_err(|err| err.to_string())?;
    let Some(last_seed) = cli
        .seed_start
        .checked_add(cli.trials.saturating_sub(1) as u64)
    else {
        return Err("The seed range overflows".into());
    };
    if cli.trials == 0
        || last_seed > u64::from(u32::MAX)
        || cli.n_jobs != 1
        || cli.pop_size != fixture.starting_graphs.len()
        || cli.timeout_seconds.is_some()
    {
        return Err("Use the fixture population, one worker, valid limits and 32-bit seeds".into());
    }
    let trace = cli.mode == "core-trace";
    let initial: Vec<_> = fixture
        .starting_graphs
        .iter()
        .map(|case| case.graph.clone())
        .collect();
    let mut trials = Vec::with_capacity(cli.trials);
    for seed in cli.seed_start..=last_seed {
        trials.push(if trace {
            run_trace(&fixture, seed)?
        } else {
            run_search(cli, &fixture, &initial, seed)
        });
    }
    let working_tree = command(root, "git", &["status", "--porcelain"])?;
    Ok(Report {
        schema: SCHEMA.into(),
        mode: cli.mode.clone(),
        implementation: "rust".into(),
        environment: json!({
            "host": command(root, "hostname", &[])?,
            "os": command(root, "uname", &["-s"])?,
            "machine": command(root, "uname", &["-m"])?,
            "revision": command(root, "git", &["rev-parse", "HEAD"])?,
            "working_tree": if working_tree.is_empty() { "clean" } else { "dirty" },
            "source_status": working_tree,
            "rustc": command(root, "rustc", &["--version"])?,
            "build_profile": "release",
        }),
        config: Config {
            controls: Controls {
                fixture_fingerprint: command(root, "git", &["hash-object", FIXTURE])?,
                fixture_reference: fixture.reference.revision,
                pop_size: cli.pop_size,
                n_jobs: cli.n_jobs,
                generations: (!trace).then_some(cli.generations),
                max_evaluations: (!trace).then_some(cli.max_evaluations),
                operations: fixture.operations,
                target_operation: fixture.target_operation,
            },
            policy: if trace { "fixed_graph_checks" } else {
                "tournament with replacement, best parent and offspring survive, no batch retries, single-node mutation"
            }.into(),
        },
        trials,
    })
}

fn comparable_work(a: &Trial, b: &Trial) -> bool {
    a.error.is_none()
        && b.error.is_none()
        && (
            a.attempted,
            a.successful,
            a.failed,
            a.reused,
            a.evolution_steps,
            a.objective_calls,
        ) == (
            b.attempted,
            b.successful,
            b.failed,
            b.reused,
            b.evolution_steps,
            b.objective_calls,
        )
}

pub(super) fn compare(left: Value, right: Value) -> Result<(), String> {
    let left: Report = serde_json::from_value(left).map_err(|err| err.to_string())?;
    let right: Report = serde_json::from_value(right).map_err(|err| err.to_string())?;
    if left.schema != SCHEMA
        || right.schema != SCHEMA
        || !matches!(left.mode.as_str(), "core-trace" | "core-search")
        || left.mode != right.mode
        || left.config.controls != right.config.controls
        || left.trials.is_empty()
        || !left
            .trials
            .iter()
            .map(|trial| trial.seed)
            .eq(right.trials.iter().map(|trial| trial.seed))
    {
        return Err("Reports must have matching modes, fixtures, controls and seeds".into());
    }
    for report in [&left, &right] {
        let limits = &report.config.controls;
        if report.trials.iter().any(|trial| {
            trial.successful.checked_add(trial.failed) != Some(trial.attempted)
                || trial.evaluator_seconds < 0.0
                || trial.evaluator_seconds > trial.wall_seconds
                || limits
                    .max_evaluations
                    .is_some_and(|limit| trial.attempted > limit)
                || limits
                    .generations
                    .is_some_and(|limit| trial.evolution_steps > limit)
        }) {
            return Err(format!(
                "Invalid counts or timings in {} report",
                report.implementation
            ));
        }
    }
    let trace = left.mode == "core-trace";
    let paired = left.trials.iter().zip(&right.trials);
    if trace
        && !paired
            .clone()
            .all(|(a, b)| !a.observed.is_empty() && a.observed == b.observed)
    {
        return Err("Fixed trace outputs differ".into());
    }
    println!(
        "{:<10} {:>12} {:>12} {:>12} {:>12} {:>12}",
        "impl", "attempts", "success", "failed", "best mean", "wall mean s"
    );
    for report in [&left, &right] {
        let scores: Vec<_> = report
            .trials
            .iter()
            .filter_map(|trial| trial.best_fitness)
            .collect();
        let times: Vec<_> = report
            .trials
            .iter()
            .map(|trial| trial.wall_seconds)
            .collect();
        println!(
            "{:<10} {:>12} {:>12} {:>12} {:>12} {:>12.6}",
            report.implementation,
            report
                .trials
                .iter()
                .map(|trial| trial.attempted)
                .sum::<usize>(),
            report
                .trials
                .iter()
                .map(|trial| trial.successful)
                .sum::<usize>(),
            report
                .trials
                .iter()
                .map(|trial| trial.failed)
                .sum::<usize>(),
            super::fmt_opt(super::mean(&scores)),
            super::mean(&times).unwrap()
        );
        println!("{} policy: {}", report.implementation, report.config.policy);
    }
    let same_host = ["host", "os", "machine"].iter().all(|&key| {
        left.environment[key].is_string() && left.environment[key] == right.environment[key]
    });
    if trace {
        println!(
            "Fixed trace outputs match for all {} trials.",
            left.trials.len()
        );
    }
    if !same_host
        || left.config.policy != right.config.policy
        || !paired.clone().all(|(a, b)| comparable_work(a, b))
    {
        println!("Timing ratio withheld because host, policy or executed work differs.");
    } else if paired.clone().all(|(a, b)| {
        a.wall_seconds > 0.0
            && b.wall_seconds > 0.0
            && a.best_fitness.is_some()
            && a.best_fitness == b.best_fitness
    }) {
        let left_time: f64 = left.trials.iter().map(|trial| trial.wall_seconds).sum();
        let right_time: f64 = right.trials.iter().map(|trial| trial.wall_seconds).sum();
        println!(
            "{} / {} elapsed ratio for this workload: {:.2}x",
            left.implementation,
            right.implementation,
            left_time / right_time
        );
    } else {
        println!("Timing ratio withheld because timing or fitness is incomparable.");
    }
    Ok(())
}
