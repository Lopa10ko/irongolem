mod cv;
mod timed;
mod worker;

use std::collections::{BTreeMap, HashSet};
use std::ffi::OsString;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode};
use std::time::{Instant, SystemTime, UNIX_EPOCH};

use irongolem::golem::dag::{ConvertedGraph, ConvertedNode};
use irongolem::golem::optimisers::genetic::{
    optimise_bounded_distinct, optimise_bounded_with, optimise_bounded_with_mutation,
    EvaluationRequest, EvaluationResult, GeneticRng, GraphSource, IndexedGraph, MutationProposal,
    OptNodeFactory, RunReport, SearchConfig, StopReason,
};
use serde::Deserialize;
use serde_json::{json, Value};

use worker::{Worker, REQUEST_DEADLINE, STARTUP_DEADLINE};

const GROUPS: [[&str; 2]; 2] = [["scaling", "normalization"], ["logit", "knn"]];
const MAX_ATTEMPTS: usize = 12;
const MAX_STEPS: usize = 5;
const BRANCHING_MAX_ATTEMPTS: usize = 60;
const BRANCHING_MAX_STEPS: usize = 9;
const DISTINCT_POLICY: &str = "distinct-v1";
const BRANCHING_GROUPS: [&[&str]; 2] = [
    &["scaling", "normalization", "poly_features"],
    &["logit", "knn"],
];

#[derive(Deserialize)]
struct Catalogue {
    version: u8,
    graphs: BTreeMap<String, ConvertedGraph>,
    neighbors: BTreeMap<String, BTreeMap<String, Vec<String>>>,
    starters: Vec<String>,
    #[serde(skip)]
    ids: BTreeMap<String, String>,
}

impl Catalogue {
    fn load(path: &Path) -> Result<Self, String> {
        let contents = fs::read(path).map_err(|error| error.to_string())?;
        let mut catalogue: Self =
            serde_json::from_slice(&contents).map_err(|error| error.to_string())?;
        if catalogue.version != 1
            || catalogue.graphs.len() != 1110
            || catalogue.starters.len() != 6
            || catalogue.starters.iter().collect::<HashSet<_>>().len() != 6
            || catalogue
                .starters
                .iter()
                .any(|id| !catalogue.graphs.contains_key(id))
            || catalogue.graphs.keys().ne(catalogue.neighbors.keys())
        {
            return Err("Invalid branching graph catalogue".into());
        }
        for (id, graph) in &catalogue.graphs {
            graph.to_dag()?;
            if catalogue
                .ids
                .insert(serde_json::to_string(graph).unwrap(), id.clone())
                .is_some()
            {
                return Err("Duplicate graph in branching catalogue".into());
            }
            let families = &catalogue.neighbors[id];
            if families.keys().map(String::as_str).ne([
                "branch",
                "insertion",
                "removal",
                "replacement",
            ]) || families.values().any(|items| {
                !items.windows(2).all(|pair| pair[0] < pair[1])
                    || items
                        .iter()
                        .any(|target| target == id || !catalogue.graphs.contains_key(target))
            }) {
                return Err(format!("Invalid edit destinations for {id}"));
            }
        }
        Ok(catalogue)
    }

    fn id(&self, graph: &ConvertedGraph) -> Option<&str> {
        let key = serde_json::to_string(graph).ok()?;
        self.ids.get(&key).map(String::as_str)
    }

    fn indexed(&self) -> (Vec<IndexedGraph<'_>>, Vec<usize>) {
        let indices: BTreeMap<_, _> = self
            .graphs
            .keys()
            .enumerate()
            .map(|(index, id)| (id, index))
            .collect();
        let space = self
            .graphs
            .iter()
            .map(|(id, graph)| IndexedGraph {
                graph,
                edits: self.neighbors[id]
                    .iter()
                    .map(|(name, ids)| (name.as_str(), ids.iter().map(|id| indices[id]).collect()))
                    .collect(),
            })
            .collect();
        let starters = self.starters.iter().map(|id| indices[id]).collect();
        (space, starters)
    }

    fn mutate(
        &self,
        graph: &ConvertedGraph,
        rng: &GeneticRng,
    ) -> Result<Option<MutationProposal>, String> {
        let id = self
            .id(graph)
            .ok_or("Parent is absent from the branching catalogue")?;
        let families: Vec<_> = self.neighbors[id]
            .iter()
            .filter(|(_, items)| !items.is_empty())
            .collect();
        Ok(rng.random_choice(&families).map(|(family, items)| {
            let destination = rng
                .random_choice(items)
                .expect("A mutation family has legal destinations");
            MutationProposal {
                graph: self.graphs[&destination].clone(),
                edit: Some(family.clone()),
            }
        }))
    }
}

struct Args {
    python: OsString,
    fedot: OsString,
    golem: OsString,
    output: PathBuf,
    seed: Option<u64>,
    split_manifest: Option<PathBuf>,
    dag_parity: bool,
    cv_folds: Option<PathBuf>,
    branching_catalogue: Option<PathBuf>,
    distinct: bool,
}

impl Args {
    fn parse() -> Result<Self, String> {
        let mut args = std::env::args_os().skip(1);
        let mut flags = BTreeMap::new();
        let mut verify_batch = false;
        let mut dag_parity = false;
        let mut cv_parity = false;
        while let Some(flag) = args.next() {
            if flag == "--verify-batch" && !verify_batch {
                verify_batch = true;
                continue;
            }
            if flag == "--verify-dag-batch" && !dag_parity {
                dag_parity = true;
                continue;
            }
            if flag == "--verify-cv-batch" && !cv_parity {
                cv_parity = true;
                continue;
            }
            if ![
                "--python",
                "--fedot-root",
                "--golem-root",
                "--output",
                "--seed",
                "--split-manifest",
                "--branching-catalogue",
                "--cv-folds",
                "--search-policy",
            ]
            .iter()
            .any(|expected| flag == *expected)
            {
                return Err(format!("Unexpected argument {}", flag.to_string_lossy()));
            }
            let value = args
                .next()
                .ok_or_else(|| format!("Missing value for {flag:?}"))?;
            if flags.insert(flag.clone(), value).is_some() {
                return Err(format!("Repeated argument {flag:?}"));
            }
        }
        let mut required = |key| {
            flags
                .remove(&OsString::from(key))
                .ok_or_else(|| format!("Missing {key}"))
        };
        let python = required("--python")?;
        let fedot = required("--fedot-root")?;
        let golem = required("--golem-root")?;
        let output = required("--output")?.into();
        let branching_catalogue = flags
            .remove(&OsString::from("--branching-catalogue"))
            .map(PathBuf::from);
        let split_manifest = flags
            .remove(&OsString::from("--split-manifest"))
            .map(PathBuf::from);
        let cv_folds = flags
            .remove(&OsString::from("--cv-folds"))
            .map(PathBuf::from);
        if [verify_batch, dag_parity, cv_parity]
            .into_iter()
            .filter(|mode| *mode)
            .count()
            > 1
        {
            return Err("Supply only one parity check".into());
        }
        if (cv_parity && cv_folds.is_none())
            || (cv_folds.is_some() && (branching_catalogue.is_none() || verify_batch || dag_parity))
        {
            return Err(
                "CV requires --cv-folds, a branching catalogue, and a CV-compatible mode".into(),
            );
        }
        if branching_catalogue.is_some() && (verify_batch || dag_parity || split_manifest.is_none())
        {
            return Err(
                "The branching catalogue requires a development split and a search seed".into(),
            );
        }
        let finalist = cv_folds.is_some()
            && split_manifest.as_deref().is_some_and(|path| {
                read_split_manifest(path).is_some_and(|manifest| timed::finalist_profile(&manifest))
            });
        let max_seed = if finalist {
            50
        } else if branching_catalogue.is_some() {
            10
        } else {
            3
        };
        let seed = match (
            verify_batch || dag_parity || cv_parity,
            flags.remove(&OsString::from("--seed")),
        ) {
            (true, None) => None,
            (false, Some(seed)) => {
                let seed = seed
                    .to_str()
                    .and_then(|s| s.parse().ok())
                    .filter(|seed| (1..=max_seed).contains(seed));
                Some(seed.ok_or_else(|| format!("Expected search seed from 1 to {max_seed}"))?)
            }
            _ => return Err("Supply a search seed or one parity check".into()),
        };
        let distinct = match flags.remove(&OsString::from("--search-policy")) {
            None => false,
            Some(policy) if policy == DISTINCT_POLICY && cv_folds.is_some() && seed.is_some() => {
                true
            }
            _ => return Err("The distinct-v1 policy requires a CV search seed and folds".into()),
        };
        Ok(Self {
            python,
            fedot,
            golem,
            output,
            seed,
            dag_parity: dag_parity || cv_parity,
            cv_folds,
            split_manifest,
            branching_catalogue,
            distinct,
        })
    }
}

fn graph(primary: &str, root: &str) -> ConvertedGraph {
    ConvertedGraph {
        nodes: [primary, root]
            .map(|name| ConvertedNode {
                name: name.into(),
                params: BTreeMap::new(),
            })
            .to_vec(),
        edges: vec![(0, 1)],
    }
}

fn verify_graph(graph: &ConvertedGraph) -> bool {
    let (2, &[(parent, child)]) = (graph.nodes.len(), graph.edges.as_slice()) else {
        return false;
    };
    graph
        .nodes
        .get(parent)
        .is_some_and(|node| GROUPS[0].contains(&node.name.as_str()))
        && graph
            .nodes
            .get(child)
            .is_some_and(|node| GROUPS[1].contains(&node.name.as_str()))
}

fn json_id(result: &Value) -> Result<usize, String> {
    result["id"]
        .as_u64()
        .and_then(|id| usize::try_from(id).ok())
        .ok_or_else(|| "FEDOT reply has an unreadable individual ID".into())
}

fn wall_time_ns() -> u128 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .expect("system clock after Unix epoch")
        .as_nanos()
}

fn seconds(value: &Value, field: &str) -> Result<f64, String> {
    value[field]
        .as_f64()
        .filter(|value| value.is_finite() && *value >= 0.0)
        .ok_or_else(|| format!("Invalid FEDOT timing {field}"))
}

fn validate_result(
    result: &Value,
    score_key: &str,
    fit_rows: &Value,
    score_rows: &Value,
    n_classes: u64,
) -> Result<(), String> {
    let fit_started = result["fit_started"].as_bool().ok_or("Missing fit state")?;
    let fit_completed = result["fit_completed"]
        .as_bool()
        .ok_or("Missing fit completion state")?;
    for field in ["fit_seconds", "score_seconds", "evaluation_other_seconds"] {
        seconds(result, field)?;
    }
    if let Some(error) = result.get("error") {
        let expected = match error["stage"].as_str() {
            Some("validation") => (false, false),
            Some("fit") => (true, false),
            Some("score") => (true, true),
            _ => return Err("Invalid FEDOT failure stage".into()),
        };
        if (fit_started, fit_completed) == expected
            && error["message"].is_string()
            && result.get(score_key).is_none()
        {
            return Ok(());
        }
        return Err("Inconsistent FEDOT failure outcome".into());
    }
    let range = if score_key == "fitness" {
        -1.0..=0.0
    } else {
        0.0..=1.0
    };
    if !result[score_key]
        .as_f64()
        .is_some_and(|value| range.contains(&value))
        || !fit_started
        || !fit_completed
        || result["fit_rows"] != *fit_rows
        || result["score_rows"] != *score_rows
    {
        return Err("Invalid FEDOT successful outcome".into());
    }
    let labels = result["predictions"]
        .as_array()
        .ok_or("Missing FEDOT predictions")?;
    let rows = score_rows
        .as_array()
        .ok_or("Missing expected scoring rows")?;
    if labels.len() != rows.len()
        || !labels.iter().zip(rows).all(|(item, row)| {
            item["row_id"] == *row
                && item["label"]
                    .as_u64()
                    .is_some_and(|label| label < n_classes)
        })
    {
        return Err("FEDOT predictions do not match the scoring rows".into());
    }
    Ok(())
}

#[derive(Default)]
struct Exchanges<'a> {
    observations: BTreeMap<usize, (Option<Value>, f64)>,
    batches: Vec<Value>,
    cv: Option<&'a cv::Workload>,
}

impl Exchanges<'_> {
    fn evaluate(
        &mut self,
        worker: &mut Worker,
        batch: &[EvaluationRequest],
        manifest: &Value,
        search_start: Instant,
        capture_graph: bool,
    ) -> Result<Vec<EvaluationResult>, String> {
        let started = Instant::now();
        let splits = &manifest["splits"];
        let n_classes = manifest["n_classes"]
            .as_u64()
            .ok_or("Missing class count")?;
        let request = json!({
            "kind": "evaluate", "capture_graph": capture_graph,
            "individuals": batch.iter().map(|request| json!({"id": request.id, "graph": request.graph}))
                .collect::<Vec<_>>(),
        });
        let deadline = self.cv.map_or(REQUEST_DEADLINE, |_| cv::REQUEST_DEADLINE);
        let submitted: HashSet<_> = batch.iter().map(|request| request.id).collect();
        for id in &submitted {
            self.observations.insert(*id, (None, 0.0));
        }
        let returned = worker
            .exchange(request, "evaluated", deadline)
            .and_then(|reply| {
                let time = seconds(&reply, "worker_seconds")?;
                let replies = reply["results"]
                    .as_array()
                    .ok_or("Missing FEDOT result list")?;
                let ids = replies.iter().map(json_id).collect::<Result<Vec<_>, _>>()?;
                Ok((
                    time,
                    ids.into_iter()
                        .zip(replies.iter().cloned())
                        .collect::<Vec<_>>(),
                ))
            });
        let mut record = json!({
            "ids": batch.iter().map(|request| request.id).collect::<Vec<_>>(),
            "worker_seconds": null,
        });
        let result = match returned {
            Ok((worker_seconds, replies)) => {
                record["worker_seconds"] = worker_seconds.into();
                let mut seen = HashSet::new();
                Ok(replies
                    .into_iter()
                    .map(|(id, reply)| {
                        let validation = if let Some(cv) = self.cv {
                            cv.validate_outcome(&reply)
                        } else {
                            validate_result(
                                &reply,
                                "fitness",
                                &splits["train"],
                                &splits["validation"],
                                n_classes,
                            )
                        };
                        let valid = validation.is_ok();
                        let fitness = validation.and_then(|()| {
                            reply["fitness"].as_f64().ok_or_else(|| {
                                reply["error"]["message"]
                                    .as_str()
                                    .expect("validated error message")
                                    .to_owned()
                            })
                        });
                        if submitted.contains(&id) {
                            self.observations.get_mut(&id).unwrap().0 = if seen.insert(id) && valid
                            {
                                Some(reply)
                            } else {
                                None
                            };
                        }
                        EvaluationResult { id, fitness }
                    })
                    .collect())
            }
            Err(reason) => {
                record["error"] = json!(reason);
                Err(reason)
            }
        };
        let finished = Instant::now();
        let elapsed = finished.duration_since(search_start).as_secs_f64();
        record["round_trip_seconds"] = json!(finished.duration_since(started).as_secs_f64());
        record["elapsed_search_seconds"] = json!(elapsed);
        for id in submitted {
            self.observations.get_mut(&id).unwrap().1 = elapsed;
        }
        self.batches.push(record);
        result
    }
}

fn exchange_failure(id: usize, message: &str) -> Value {
    json!({
        "id": id, "fit_started": null, "fit_completed": null,
        "error": {"stage": "exchange", "message": message},
    })
}

fn stop_reason(reason: &StopReason) -> &'static str {
    match reason {
        StopReason::NoValidInitialGraph => "no_valid_initial_graph",
        StopReason::EvaluationLimit => "evaluation_limit",
        StopReason::NoScoredParents => "no_scored_parents",
        StopReason::GenerationLimit => "generation_limit",
        StopReason::NoValidOffspring => "no_valid_offspring",
        StopReason::EvaluatorInterrupted => "evaluator_interrupted",
    }
}

fn observation_log(report: &RunReport, exchanges: &Exchanges) -> Vec<Value> {
    report
        .evaluations
        .iter()
        .map(|evaluation| {
            let (payload, elapsed) = &exchanges.observations[&evaluation.id];
            let mut entry = payload.clone().unwrap_or_else(|| {
                let mut entry =
                    exchange_failure(evaluation.id, evaluation.fitness.as_ref().unwrap_err());
                if exchanges.cv.is_some() {
                    entry["charged_slots"] = json!(cv::FOLD_COUNT);
                    entry["folds"] = cv::interrupted_folds();
                }
                entry
            });
            entry["graph"] = json!(evaluation.graph);
            entry["parent_id"] = json!(evaluation.parent_id);
            entry["generation"] = json!(evaluation.generation);
            entry["elapsed_search_seconds"] = json!(elapsed);
            entry
        })
        .collect()
}

fn run_search(
    worker: &mut Worker,
    manifest: &Value,
    seed: u64,
    startup: f64,
    catalogue: Option<&Catalogue>,
    cv: Option<&cv::Workload>,
) -> Result<Value, String> {
    let initial = [graph("scaling", "logit"), graph("normalization", "knn")];
    let groups = GROUPS
        .map(|group| group.map(str::to_owned).to_vec())
        .to_vec();
    let factory = OptNodeFactory::from_operation_groups(groups);
    let config = SearchConfig {
        seed,
        max_generations: catalogue.map_or(MAX_STEPS, |_| BRANCHING_MAX_STEPS),
        max_evaluations: cv.map_or_else(
            || catalogue.map_or(MAX_ATTEMPTS, |_| BRANCHING_MAX_ATTEMPTS),
            |workload| workload.max_submissions(cv::FIT_BUDGET),
        ),
        operations: factory.get_all_available_operations(),
    };
    let mut exchanges = Exchanges {
        cv,
        ..Exchanges::default()
    };
    let splits = &manifest["splits"];
    let search_started_unix_ns = wall_time_ns();
    let start = Instant::now();
    let evaluate =
        |batch: &[EvaluationRequest]| exchanges.evaluate(worker, batch, manifest, start, false);
    let report = if let Some(catalogue) = catalogue {
        if manifest["search_policy"] == DISTINCT_POLICY {
            let (space, starters) = catalogue.indexed();
            optimise_bounded_distinct(
                &space,
                &starters,
                &config,
                |graph| catalogue.id(graph).is_some(),
                evaluate,
            )?
        } else {
            let starters: Vec<_> = catalogue
                .starters
                .iter()
                .map(|id| catalogue.graphs[id].clone())
                .collect();
            optimise_bounded_with_mutation(
                &starters,
                &config,
                |graph| catalogue.id(graph).is_some(),
                |graph, rng| catalogue.mutate(graph, rng),
                evaluate,
            )
        }
    } else {
        optimise_bounded_with(&initial, &config, &factory, verify_graph, evaluate)
    };
    let search_seconds = start.elapsed().as_secs_f64();
    let mut entries = observation_log(&report, &exchanges);
    if let Some(catalogue) = catalogue {
        for (entry, evaluation) in entries.iter_mut().zip(&report.evaluations) {
            entry["graph_id"] = json!(catalogue.id(&evaluation.graph));
            entry["edit"] = json!(evaluation.edit);
        }
    }
    let mut result = json!({
        "implementation": "rust", "manifest": manifest,
        "search_started_unix_ns": search_started_unix_ns, "winner_selected_unix_ns": null,
        "counts": {
            "attempted": report.counts.attempted, "failed": report.counts.failed,
            "successful": report.counts.successful, "reused": report.counts.reused,
        },
        "evolution_steps": report.evolution_steps, "stop_reason": stop_reason(&report.stop_reason),
        "interruption": report.interruption, "generations": report.generations,
        "unknown_result_ids": report.unknown_result_ids,
        "rejected_graphs": report.rejected_graphs.iter().map(|entry| {
            let (initial, id) = match entry.source {
                GraphSource::Initial(id) => (true, id), GraphSource::Offspring(id) => (false, id),
            };
            json!({"initial": initial, "source_id": id, "generation": entry.generation, "reason": entry.reason})
        }).collect::<Vec<_>>(),
        "winner": null, "refit": null,
    });
    let mut best = None::<f64>;
    if cv.is_some() {
        cv::add_work_counts(&mut result["counts"], &entries);
    }
    if manifest["search_policy"] == DISTINCT_POLICY {
        result["counts"]["distinct_graphs"] = json!(entries
            .iter()
            .filter_map(|row| row["graph_id"].as_str())
            .collect::<HashSet<_>>()
            .len());
        result["counts"]["filtered_edits"] =
            json!(report.filtered_edits.last().copied().unwrap_or_default());
        result["filtered_edits_by_generation"] = json!(report.filtered_edits);
    }
    result["curve"] = json!(entries
        .iter()
        .map(|entry| {
            if let Some(fitness) = entry["fitness"].as_f64() {
                best = Some(best.map_or(-fitness, |current| current.max(-fitness)));
            }
            json!({"attempt": json_id(entry).unwrap() + 1, "best_validation_f1": best,
            "elapsed_search_seconds": entry["elapsed_search_seconds"]})
        })
        .collect::<Vec<_>>());
    let sum = |records: &[Value], key| {
        records
            .iter()
            .filter_map(|item| item[key].as_f64())
            .sum::<f64>()
    };
    let fit = sum(&entries, "fit_seconds");
    let score = sum(&entries, "score_seconds");
    let round_trip = sum(&exchanges.batches, "round_trip_seconds");
    let (exchange, child_seconds) =
        exchanges
            .batches
            .iter()
            .fold((0.0, 0.0), |(outside, inside), batch| {
                let wall = batch["round_trip_seconds"].as_f64().unwrap();
                let worker = batch["worker_seconds"]
                    .as_f64()
                    .unwrap_or_default()
                    .min(wall);
                (outside + wall - worker, inside + worker)
            });
    let unknown_phase = if result["interruption"].is_null() {
        0.0
    } else {
        exchanges
            .batches
            .last()
            .and_then(|batch| batch["round_trip_seconds"].as_f64())
            .unwrap_or_default()
    };
    result["timings"] = json!({
        "startup_seconds": startup, "search_seconds": search_seconds, "fit_seconds": fit,
        "score_seconds": score, "evaluation_other_seconds": (child_seconds - fit - score).max(0.0),
        "exchange_seconds": (exchange - unknown_phase).max(0.0), "unclassified_exchange_seconds": unknown_phase,
        "evolution_seconds": (search_seconds - round_trip).max(0.0),
        "dispatcher_other_seconds": 0.0, "search_other_seconds": 0.0,
        "final_refit_seconds": null, "final_score_seconds": null, "final_wall_seconds": null,
    });
    result["evaluations"] = json!(entries);
    result["batches"] = json!(exchanges.batches);

    if let Some(winner) = report.best().filter(|_| {
        report.interruption.is_none()
            && (catalogue.is_none()
                || matches!(
                    report.stop_reason,
                    StopReason::EvaluationLimit | StopReason::GenerationLimit
                ))
    }) {
        result["winner"] = json!({"id": winner.id, "graph": winner.graph, "fitness": winner.fitness.as_ref().unwrap()});
        result["winner_selected_unix_ns"] = json!(wall_time_ns());
        if let Some(catalogue) = catalogue {
            result["winner"]["graph_id"] = json!(catalogue.id(&winner.graph));
            return Ok(result);
        }
        let started = Instant::now();
        let mut final_rows: Vec<_> = splits["train"]
            .as_array()
            .unwrap()
            .iter()
            .chain(splits["validation"].as_array().unwrap())
            .map(|row| row.as_u64().unwrap())
            .collect();
        final_rows.sort_unstable();
        let mut refit = worker
            .exchange(
                json!({
                    "kind": "refit_selected", "id": winner.id, "graph": winner.graph,
                }),
                "refit_result",
                REQUEST_DEADLINE,
            )
            .and_then(|reply| {
                if json_id(&reply)? != winner.id {
                    return Err("FEDOT returned a different refit ID".into());
                }
                validate_result(
                    &reply,
                    "test_f1",
                    &json!(final_rows),
                    &splits["test"],
                    manifest["n_classes"]
                        .as_u64()
                        .expect("verified class count"),
                )?;
                Ok(reply)
            })
            .unwrap_or_else(|error| exchange_failure(winner.id, &error));
        result["timings"]["final_wall_seconds"] = json!(started.elapsed().as_secs_f64());
        result["timings"]["final_refit_seconds"] = refit["fit_seconds"].clone();
        result["timings"]["final_score_seconds"] = refit["score_seconds"].clone();
        refit["graph"] = json!(winner.graph);
        result["refit"] = refit;
    }
    Ok(result)
}

fn verify_batch(worker: &mut Worker, manifest: &Value) -> Result<Value, String> {
    let mut graphs = GROUPS[0]
        .iter()
        .flat_map(|primary| GROUPS[1].iter().map(move |root| graph(primary, root)))
        .collect::<Vec<_>>();
    graphs[0].nodes[1].params.insert("C".into(), json!(0.75));
    graphs.push(graph("knn", "scaling"));
    let mut forced = graph("scaling", "logit");
    forced.nodes[1].params.insert("C".into(), json!(-1.0));
    graphs.push(forced);
    let requests = graphs
        .into_iter()
        .enumerate()
        .map(|(id, graph)| EvaluationRequest { id, graph })
        .collect::<Vec<_>>();
    let mut exchanges = Exchanges::default();
    exchanges.evaluate(worker, &requests, manifest, Instant::now(), true)?;
    let records = requests
        .iter()
        .map(|request| {
            let Some(mut item) = exchanges.observations[&request.id].0.clone() else {
                return Err(format!("Missing valid parity reply for {}", request.id));
            };
            item["graph"] = json!(request.graph);
            Ok(item)
        })
        .collect::<Result<Vec<_>, String>>()?;
    Ok(json!({"manifest": manifest, "evaluations": records}))
}

fn verify_dag_batch(
    worker: &mut Worker,
    manifest: &Value,
    cv: Option<&cv::Workload>,
) -> Result<Value, String> {
    let fixtures: Value = serde_json::from_str(include_str!("dag-fixtures.json"))
        .map_err(|error| error.to_string())?;
    let mut batch = Vec::new();
    for name in [
        "deep_linear",
        "polynomial_starter",
        "independent_branches",
        "shared_ancestor",
    ] {
        for fault in [None, Some("shuffle")] {
            batch.push(json!({"id": batch.len(), "graph": fixtures[name], "row_fault": fault}));
        }
    }
    for fault in ["missing", "duplicate", "fit_targets", "score_targets"] {
        batch.push(json!({
            "id": batch.len(), "graph": fixtures["shared_ancestor"], "row_fault": fault,
        }));
    }
    let reply = worker.exchange(
        json!({"kind": "evaluate", "capture_graph": true, "individuals": batch}),
        "evaluated",
        cv.map_or(REQUEST_DEADLINE, |_| cv::REQUEST_DEADLINE),
    )?;
    let mut by_id = BTreeMap::new();
    let splits = &manifest["splits"];
    let classes = manifest["n_classes"]
        .as_u64()
        .expect("verified class count");
    for result in reply["results"]
        .as_array()
        .ok_or("Missing DAG parity results")?
    {
        let id = json_id(result)?;
        if let Some(cv) = cv {
            cv.validate_outcome(result)?;
        } else {
            validate_result(
                result,
                "fitness",
                &splits["train"],
                &splits["validation"],
                classes,
            )?;
        }
        if by_id.insert(id, result).is_some() {
            return Err("Duplicate result in DAG parity batch".into());
        }
    }
    if by_id.keys().copied().ne(0..batch.len()) {
        return Err("DAG parity batch did not return every requested ID".into());
    }
    let mut report =
        json!({"manifest": manifest, "evaluations": by_id.into_values().collect::<Vec<_>>()});
    if cv.is_some() {
        let starters: Vec<ConvertedGraph> =
            serde_json::from_value(manifest["starting_graphs"].clone())
                .map_err(|error| error.to_string())?;
        let requests: Vec<_> = starters
            .into_iter()
            .enumerate()
            .map(|(id, graph)| EvaluationRequest { id, graph })
            .collect();
        let mut exchange = Exchanges {
            cv,
            ..Exchanges::default()
        };
        let outcomes = exchange.evaluate(
            worker,
            &requests,
            manifest,
            Instant::now(),
            timed::timed_profile(manifest),
        )?;
        if outcomes.len() != requests.len()
            || outcomes.iter().any(|outcome| outcome.fitness.is_err())
        {
            return Err("Incomplete CV starter parity run".into());
        }
        report["starters"] = json!(exchange
            .observations
            .into_values()
            .map(|(value, _)| value)
            .collect::<Vec<_>>());
    }
    Ok(report)
}

fn source_manifest(project: &Path) -> Result<Value, String> {
    let git = |args: &[&str]| {
        let output = Command::new("git")
            .arg("-C")
            .arg(project)
            .args(args)
            .output()
            .map_err(|error| error.to_string())?;
        if !output.status.success() {
            return Err(String::from_utf8_lossy(&output.stderr).trim().to_owned());
        }
        Ok(String::from_utf8_lossy(&output.stdout).trim().to_owned())
    };
    Ok(json!({
        "irongolem_revision": git(&["rev-parse", "HEAD"])?,
        "irongolem_dirty": !git(&["status", "--porcelain", "--untracked-files=normal"])?.is_empty(),
        "build_profile": if cfg!(debug_assertions) { "debug" } else { "release" },
    }))
}

fn read_split_manifest(path: &Path) -> Option<Value> {
    fs::read(path)
        .ok()
        .and_then(|data| serde_json::from_slice(&data).ok())
}

fn check_manifest(manifest: &Value, branching: bool, cv: bool) -> Result<(), String> {
    let splits = &manifest["splits"];
    let n_rows = manifest["n_rows"]
        .as_u64()
        .ok_or("Missing dataset row count")?;
    let names: &[&str] = if cv && timed::finalist_profile(manifest) {
        &["development", "confirmation", "test"]
    } else if cv {
        &["development", "test"]
    } else {
        &["train", "validation", "test"]
    };
    let rows = names
        .iter()
        .copied()
        .map(|key| {
            splits[key]
                .as_array()
                .filter(|rows| !rows.is_empty())
                .and_then(|rows| rows.iter().map(Value::as_u64).collect::<Option<Vec<_>>>())
                .filter(|rows| rows.is_sorted())
                .ok_or("FEDOT worker supplied invalid splits")
        })
        .collect::<Result<Vec<_>, _>>()?;
    let mut combined = rows.into_iter().flatten().collect::<Vec<_>>();
    combined.sort_unstable();
    let valid_limits = if timed::timed_profile(manifest) {
        cv && manifest["time_budget_ns"] == timed::TIME_BUDGET_NS
            && manifest["shutdown_tolerance_ns"] == timed::SHUTDOWN_TOLERANCE_NS
    } else {
        manifest["max_attempts"]
            == if branching {
                BRANCHING_MAX_ATTEMPTS
            } else {
                MAX_ATTEMPTS
            }
            && manifest["max_steps"]
                == if branching {
                    BRANCHING_MAX_STEPS
                } else {
                    MAX_STEPS
                }
    };
    let min_classes = if cv
        && matches!(
            manifest["suite_profile"].as_str(),
            Some(timed::BLOCKED_PROMOTIONS_PROFILE | timed::CROSS_RESTART_CACHE_PROFILE)
        ) {
        2
    } else {
        3
    };
    if combined.iter().copied().ne(0..n_rows)
        || manifest["operation_groups"]
            != if branching {
                json!(BRANCHING_GROUPS)
            } else {
                json!(GROUPS)
            }
        || manifest["n_classes"]
            .as_u64()
            .is_none_or(|n| n < min_classes)
        || !valid_limits
    {
        return Err("FEDOT worker workload differs from the pilot".into());
    }
    Ok(())
}

fn execute(args: &Args, journal: Option<&timed::Journal>) -> Result<Value, String> {
    let project = Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .expect("workspace root");
    let source = source_manifest(project)?;
    let started = Instant::now();
    let split_manifest = args
        .split_manifest
        .as_deref()
        .and_then(read_split_manifest)
        .unwrap_or_default();
    let window = timed::finalist_window(journal, &split_manifest, args.seed)?;
    let catalogue = args
        .branching_catalogue
        .as_deref()
        .map(Catalogue::load)
        .transpose()?;
    let cache = if journal.is_some() {
        PathBuf::from(
            std::env::var_os("IRONGOLEM_TIMED_CACHE").ok_or("Missing timed cache directory")?,
        )
        .join("rust-worker")
    } else {
        let nonce = wall_time_ns();
        std::env::temp_dir().join(format!("irongolem-fedot-{}-{nonce}", std::process::id()))
    };
    let mut command = Command::new(&args.python);
    command
        .arg("-B")
        .arg(project.join("examples/fedot_pilot/worker.py"))
        .arg("--fedot-root")
        .arg(&args.fedot)
        .arg("--golem-root")
        .arg(&args.golem)
        .arg("--cache-path")
        .arg(&cache);
    if let Some(split_manifest) = &args.split_manifest {
        command.arg("--split-manifest").arg(split_manifest);
    }
    if args.dag_parity {
        command.args(["--branching", "--dag-parity"]);
    }
    if let Some(path) = &args.branching_catalogue {
        command
            .args(["--branching", "--branching-catalogue"])
            .arg(path);
    }
    if let Some(path) = &args.cv_folds {
        command.arg("--cv-folds").arg(path);
    }
    let timed_parity =
        args.seed.is_none() && args.cv_folds.is_some() && timed::timed_profile(&split_manifest);
    if args.distinct || timed_parity {
        command
            .arg("--distinct-rust-binary")
            .arg(std::env::current_exe().map_err(|error| error.to_string())?);
    }
    let outcome = Worker::launch(&mut command, STARTUP_DEADLINE, journal.map(timed::Journal::cutoff)).and_then(|(mut worker, mut manifest)| {
        check_manifest(&manifest, args.dag_parity || catalogue.is_some(), args.cv_folds.is_some())?;
        let cv = args.cv_folds.as_deref().map(|path| cv::Workload::from_manifest(&manifest, path)).transpose()?;
        if args.seed.is_some() && args.distinct != manifest["policy_sha256"].is_string() {
            return Err("The chosen Rust policy differs from the prepared CV suite".into());
        }
        if args.seed.is_some() && timed::timed_profile(&manifest) != journal.is_some() {
            return Err("The deadline must match the prepared suite mode".into());
        }
        manifest.as_object_mut().unwrap().extend(source.as_object().unwrap().clone());
        manifest["search_seed"] = json!(args.seed);
        manifest["policy"] = json!("tournament selection, single operation replacement, retain best individuals across parents and offspring");
        if let Some(catalogue) = &catalogue {
            if manifest["catalogue_sha256"].as_str().is_none_or(|digest| digest.len() != 64) {
                return Err("FEDOT worker supplied no graph catalogue fingerprint".into());
            }
            manifest["starting_graphs"] = json!(catalogue.starters.iter().map(|id| &catalogue.graphs[id]).collect::<Vec<_>>());
            manifest["policy"] = json!("two-way tournament sampled from the current population, uniform available family and destination, retain best individuals across parents and offspring");
        }
        if args.distinct {
            manifest["search_policy"] = json!(DISTINCT_POLICY);
            manifest["policy"] = json!("tournament over scored parents with unseen legal edits, historical fallback, submit each canonical graph at most once");
        }
        if let Some(journal) = journal {
            let (Some(seed), Some(catalogue), Some(cv)) = (args.seed, catalogue.as_ref(), cv.as_ref()) else {
                return Err("Timed search requires a seed, catalogue and CV folds".into());
            };
            if !args.distinct || manifest["rust_binary_sha256"].as_str().is_none_or(|digest| digest.len() != 64) {
                return Err("Timed search requires the pinned distinct-v1 binary".into());
            }
            if let Some(window) = window {
                manifest["time_budget_ns"] = window["time_budget_ns"].clone();
                manifest["window"] = window;
            }
            journal.before_cutoff("ready", json!({"manifest": manifest}))?;
            timed::search(journal, &mut worker, &manifest, cv, catalogue, seed)?;
            return Ok(Value::Null);
        }
        let startup = started.elapsed().as_secs_f64();
        match args.seed {
            Some(seed) => run_search(&mut worker, &manifest, seed, startup, catalogue.as_ref(), cv.as_ref()),
            None if args.dag_parity => verify_dag_batch(&mut worker, &manifest, cv.as_ref()),
            None => verify_batch(&mut worker, &manifest),
        }
    });
    if let Err(error) = fs::remove_dir_all(&cache) {
        if error.kind() != std::io::ErrorKind::NotFound {
            eprintln!("Could not clean pilot cache {}: {error}", cache.display());
        }
    }
    outcome
}

fn main() -> ExitCode {
    if std::env::args_os()
        .skip(1)
        .eq([OsString::from("--timed-fixture")])
    {
        return match timed::fixture() {
            Ok(()) => ExitCode::SUCCESS,
            Err(error) => {
                eprintln!("{error}");
                ExitCode::FAILURE
            }
        };
    }
    let args = match Args::parse() {
        Ok(args) => args,
        Err(error) => {
            eprintln!("{error}\nUsage: fedot_pilot --python PATH --fedot-root PATH --golem-root PATH (--seed N | --verify-batch | --verify-dag-batch | --verify-cv-batch) --output PATH [--split-manifest PATH] [--branching-catalogue PATH] [--cv-folds PATH] [--search-policy distinct-v1]");
            return ExitCode::FAILURE;
        }
    };
    let journal = match timed::Journal::from_env() {
        Ok(journal) => journal,
        Err(error) => {
            eprintln!("{error}");
            return ExitCode::FAILURE;
        }
    };
    let outcome = execute(&args, journal.as_ref());
    if let Some(journal) = journal {
        return match outcome {
            Ok(_) => ExitCode::SUCCESS,
            Err(error) => {
                let reason = if journal.exhausted() {
                    "deadline"
                } else {
                    "driver_failure"
                };
                if let Err(journal_error) =
                    journal.event("end", json!({"reason": reason, "interruption": error}))
                {
                    eprintln!("{journal_error}");
                }
                eprintln!("{error}");
                ExitCode::FAILURE
            }
        };
    }
    let report = outcome.unwrap_or_else(|error| {
        let mut report = json!({
            "implementation": "rust", "stop_reason": "evaluator_startup_failed", "interruption": error,
            "counts": {"attempted": 0, "successful": 0, "failed": 0, "reused": 0},
            "evolution_steps": 0, "evaluations": [], "winner": null, "refit": null,
        });
        if let Some(split) = args.split_manifest.as_ref().filter(|_| args.cv_folds.is_some()) {
            cv::add_work_counts(&mut report["counts"], &[]);
            if let (Ok(raw), Ok(receipt)) = (fs::read(split), fs::read_to_string(split.with_extension("sha256"))) {
                if let Ok(manifest) = serde_json::from_slice::<Value>(&raw) {
                    report["manifest"] = json!({
                        "profile": "branching_cv", "search_seed": args.seed, "fit_budget": cv::FIT_BUDGET,
                        "dataset_id": manifest["dataset_id"], "frozen_split_sha256": receipt.trim(),
                        "folds_sha256": manifest["folds_sha256"], "catalogue_sha256": cv::CATALOGUE_SHA256,
                    });
                    if let Some(digest) = manifest["policy_sha256"].as_str() {
                        report["manifest"]["policy_sha256"] = json!(digest);
                    }
                }
            }
        }
        if args.distinct {
            report["manifest"]["search_policy"] = json!(DISTINCT_POLICY);
        }
        report
    });
    let written = serde_json::to_string_pretty(&report)
        .map_err(|error| error.to_string())
        .and_then(|mut contents| {
            contents.push('\n');
            fs::write(&args.output, contents).map_err(|error| error.to_string())
        });
    if let Err(error) = written {
        eprintln!("Could not write {}: {error}", args.output.display());
        return ExitCode::FAILURE;
    }
    if report["interruption"].is_string()
        || report["refit"]["error"].is_object()
        || (args.seed.is_some() && report["winner"].is_null())
    {
        eprintln!(
            "FEDOT pilot recorded a failed run in {}",
            args.output.display()
        );
        return ExitCode::FAILURE;
    }
    println!("{}", args.output.display());
    ExitCode::SUCCESS
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn blocked_promotions_accepts_a_binary_cv_workload() {
        let mut manifest = json!({
            "mode": "fixed_time", "suite_profile": timed::BLOCKED_PROMOTIONS_PROFILE,
            "n_rows": 6, "n_classes": 2, "operation_groups": BRANCHING_GROUPS,
            "time_budget_ns": timed::TIME_BUDGET_NS, "shutdown_tolerance_ns": timed::SHUTDOWN_TOLERANCE_NS,
            "splits": {"development": [0, 1], "confirmation": [2, 3], "test": [4, 5]},
        });
        assert!(check_manifest(&manifest, true, true).is_ok());
        manifest["suite_profile"] = json!("cv_quality_gate");
        assert!(check_manifest(&manifest, true, true).is_err());
        manifest["suite_profile"] = json!(timed::BLOCKED_PROMOTIONS_PROFILE);
        manifest["n_classes"] = json!(1);
        assert!(check_manifest(&manifest, true, true).is_err());
    }
    use std::time::Duration;

    #[test]
    fn a_mixed_reply_tracks_results_by_id_and_fails_bad_ids_only() {
        let score = |id| {
            json!({
                "id": id, "fitness": 0.0, "fit_started": true, "fit_completed": true,
                "fit_seconds": 0.0, "score_seconds": 0.0, "evaluation_other_seconds": 0.0,
            "fit_rows": [0], "score_rows": [1], "predictions": [{"row_id": 1, "label": 6}],
            })
        };
        let mut invalid = score(3);
        invalid["fitness"] = json!(99.0);
        let reply = json!({
            "kind": "evaluated", "request_id": 0, "worker_seconds": 0.0,
            "results": [score(2), score(0), score(2), score(9), score(1), invalid],
        });
        let mut command = Command::new("/bin/sh");
        command.args([
            "-c",
            r#"printf '%s\n' '{"kind":"ready","version":1,"manifest":{}}'; read line; printf '%s\n' "$1""#,
            "fake-worker",
            &reply.to_string(),
        ]);
        let (mut worker, _) = Worker::launch(&mut command, Duration::from_secs(2), None).unwrap();
        let mut exchanges = Exchanges::default();
        let initial = vec![graph("scaling", "logit"); 5];
        let factory = OptNodeFactory::new(Vec::new());
        let start = Instant::now();
        let config = SearchConfig {
            seed: 1,
            max_generations: 0,
            max_evaluations: 5,
            operations: Vec::new(),
        };
        let report = optimise_bounded_with(&initial, &config, &factory, verify_graph, |batch| {
            exchanges.evaluate(
                &mut worker,
                batch,
                &json!({"n_classes": 7, "splits": {"train": [0], "validation": [1]}}),
                start,
                false,
            )
        });
        assert_eq!(report.counts.successful, 2);
        assert_eq!(report.counts.failed, 3);
        assert_eq!(report.unknown_result_ids, [9]);
        let entries = observation_log(&report, &exchanges);
        assert_eq!(entries[0]["fitness"], 0.0);
        assert_eq!(entries[1]["fitness"], 0.0);
        assert!(entries[2]["error"]["message"]
            .as_str()
            .unwrap()
            .contains("duplicate"));
        assert!(entries[3]["error"]["message"]
            .as_str()
            .unwrap()
            .contains("Invalid"));
        assert!(entries[4]["error"]["message"]
            .as_str()
            .unwrap()
            .contains("missing"));
    }
}
