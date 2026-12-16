use std::cell::Cell;
use std::fs::{self, File, OpenOptions};
use std::io::Write;
use std::path::PathBuf;
use std::time::{Duration, Instant};

use irongolem::golem::optimisers::genetic::{
    optimise_bounded_distinct_observed, BatchEvaluation, EvaluationResult, SearchConfig,
};
use serde_json::{json, Value};

use crate::{cv, stop_reason, Catalogue, Exchanges, Worker};

#[path = "evaluation_cache.rs"]
mod evaluation_cache;

pub const TIME_BUDGET_NS: u64 = 60_000_000_000;
pub const SHUTDOWN_TOLERANCE_NS: u64 = 2_000_000_000;
const DEADLINE_REACHED: &str = "Timed search deadline reached";

pub fn now_ns() -> u64 {
    let mut time = libc::timespec {
        tv_sec: 0,
        tv_nsec: 0,
    };
    // Python's supervisor reads the same clock to set the absolute deadline.
    assert_eq!(
        unsafe { libc::clock_gettime(libc::CLOCK_MONOTONIC, &mut time) },
        0
    );
    time.tv_sec as u64 * 1_000_000_000 + time.tv_nsec as u64
}

#[derive(Clone, Copy)]
pub struct Deadline(u64);

impl Deadline {
    fn admits(self, at_ns: u64) -> bool {
        at_ns < self.0
    }

    fn includes(self, at_ns: u64) -> bool {
        at_ns <= self.0
    }

    pub fn clamp(self, wait: Duration) -> Result<Duration, String> {
        let remaining = Duration::from_nanos(self.0.saturating_sub(now_ns()));
        if remaining.is_zero() {
            return Err(DEADLINE_REACHED.into());
        }
        Ok(remaining.min(wait))
    }
}

pub struct Journal {
    file: File,
    next_sequence: Cell<Option<usize>>,
    origin: u64,
    cutoff: Deadline,
}

impl Journal {
    pub fn from_env() -> Result<Option<Self>, String> {
        let Some(directory) = std::env::var_os("IRONGOLEM_TIMED_DIR") else {
            return Ok(None);
        };
        let timestamp = |key| {
            std::env::var(key)
                .ok()
                .and_then(|value| value.parse::<u64>().ok())
                .ok_or_else(|| format!("Missing or invalid {key}"))
        };
        let origin = timestamp("IRONGOLEM_ORIGIN_NS")?;
        let deadline = timestamp("IRONGOLEM_DEADLINE_NS")?;
        if origin > now_ns() || deadline <= origin {
            return Err("Invalid monotonic timed search bounds".into());
        }
        let file = OpenOptions::new()
            .create_new(true)
            .append(true)
            .open(PathBuf::from(directory).join("driver.jsonl"))
            .map_err(|error| format!("Could not open timed driver journal: {error}"))?;
        Ok(Some(Self {
            file,
            next_sequence: Cell::new(Some(0)),
            origin,
            cutoff: Deadline(deadline),
        }))
    }

    pub fn cutoff(&self) -> Deadline {
        self.cutoff
    }

    pub fn exhausted(&self) -> bool {
        !self.cutoff.admits(now_ns())
    }

    pub fn event(&self, kind: &str, fields: Value) -> Result<(), String> {
        self.append(now_ns(), kind, fields).map(|_| ())
    }

    fn append(&self, at_ns: u64, kind: &str, mut fields: Value) -> Result<usize, String> {
        let seq = self
            .next_sequence
            .take()
            .ok_or("The timed driver journal is no longer writable")?;
        fields["seq"] = json!(seq);
        fields["at_ns"] = json!(at_ns);
        fields["kind"] = json!(kind);
        let mut frame = serde_json::to_vec(&fields).map_err(|error| error.to_string())?;
        frame.push(b'\n');
        (&self.file)
            .write_all(&frame)
            .map_err(|error| format!("Could not append timed driver event: {error}"))?;
        self.next_sequence.set(Some(seq + 1));
        Ok(seq)
    }

    pub(crate) fn before_cutoff(&self, kind: &str, fields: Value) -> Result<(), String> {
        let now = now_ns();
        if !self.cutoff.admits(now) {
            return Err(DEADLINE_REACHED.into());
        }
        self.append(now, kind, fields).map(|_| ())
    }
}

pub fn timed_profile(manifest: &Value) -> bool {
    manifest["mode"] == "fixed_time"
}

pub fn finalist_profile(manifest: &Value) -> bool {
    matches!(
        manifest["suite_profile"].as_str(),
        Some(
            "finalist_confirmation"
                | "diversity_shortlisting"
                | QUALITY_GATE_PROFILE
                | BLOCKED_PROMOTIONS_PROFILE
                | CROSS_RESTART_CACHE_PROFILE
        )
    )
}

const QUALITY_GATE_PROFILE: &str = "cv_quality_gate";
pub const BLOCKED_PROMOTIONS_PROFILE: &str = "blocked_promotions";
pub const CROSS_RESTART_CACHE_PROFILE: &str = "cross_restart_cache";

fn finalist_profile_for_dataset(dataset: &Value) -> Option<(&'static str, &'static str)> {
    match dataset.as_str()? {
        "uci-cmc" | "uci-deterding-vowel" => Some(("finalist_confirmation", "confirmation")),
        "uci-emg-gestures" | "uci-mice-protein-expression" => {
            Some(("diversity_shortlisting", "shared"))
        }
        "uci-parkinsons-telemonitoring" | "uci-wisdm-watch" => {
            Some((QUALITY_GATE_PROFILE, "shared"))
        }
        "uci-movement-aal" | "uci-uji-pen-characters-v2" => {
            Some((BLOCKED_PROMOTIONS_PROFILE, "shared"))
        }
        "uci-parkinsons-replicated" | "uci-anuran-calls" => {
            Some((CROSS_RESTART_CACHE_PROFILE, "cached"))
        }
        _ => None,
    }
}

fn finalist_budget(window: &Value, dataset: &Value, seed: u64) -> Option<u64> {
    let trial = window["trial"]
        .as_u64()
        .filter(|trial| (1..=10).contains(trial))?;
    let restart = window["restart"]
        .as_u64()
        .filter(|restart| (1..=5).contains(restart))?;
    let (profile, shared) = finalist_profile_for_dataset(dataset)?;
    let budget = match window["arm"].as_str()? {
        "rust" | "cached" if profile == CROSS_RESTART_CACHE_PROFILE && trial == 1 => TIME_BUDGET_NS,
        _ if profile == CROSS_RESTART_CACHE_PROFILE => return None,
        arm if arm == shared => TIME_BUDGET_NS,
        _ if matches!(profile, QUALITY_GATE_PROFILE | BLOCKED_PROMOTIONS_PROFILE) => return None,
        "rust" if restart == 5 => 90_000_000_000,
        "rust" => TIME_BUDGET_NS,
        _ => return None,
    };
    (window.as_object()?.len() == 7
        && window["dataset"] == *dataset
        && window["driver"] == "rust"
        && window["seed"] == seed
        && seed == 5 * (trial - 1) + restart
        && window["time_budget_ns"].as_u64() == Some(budget))
    .then_some(budget)
}

pub fn finalist_window(
    journal: Option<&Journal>,
    manifest: &Value,
    seed: Option<u64>,
) -> Result<Option<Value>, String> {
    let expected =
        finalist_profile_for_dataset(&manifest["dataset_id"]).map(|(profile, _)| profile);
    if (expected.is_some() || finalist_profile(manifest))
        && manifest["suite_profile"].as_str() != expected
    {
        return Err("Finalist split dataset does not match the profile".into());
    }
    let mut inputs = Value::Null;
    if journal.is_some() {
        let directory = std::env::var_os("IRONGOLEM_TIMED_DIR").ok_or("Missing timed directory")?;
        let path = PathBuf::from(directory).join("run-inputs.json");
        match fs::read(path) {
            Ok(bytes) => {
                inputs = serde_json::from_slice(&bytes).map_err(|error| error.to_string())?;
            }
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => (),
            Err(error) => return Err(error.to_string()),
        }
    }
    let window = inputs.get("window");
    if !finalist_profile(manifest) || seed.is_none() {
        return if window.is_none() {
            Ok(None)
        } else {
            Err("Finalist window requires a timed finalist search".into())
        };
    }
    let (Some(journal), Some(window), Some(seed)) = (journal, window, seed) else {
        return Err("Finalist search requires an assigned timed window".into());
    };
    if !timed_profile(manifest)
        || inputs["implementation"] != "rust"
        || inputs["manifest"]["policy_sha256"] != manifest["policy_sha256"]
        || finalist_budget(window, &manifest["dataset_id"], seed)
            != Some(journal.cutoff.0 - journal.origin)
    {
        return Err("Finalist window differs from the driver or prepared split".into());
    }
    Ok(Some(window.clone()))
}

pub fn search(
    journal: &Journal,
    worker: &mut Worker,
    manifest: &Value,
    workload: &cv::Workload,
    catalogue: &Catalogue,
    seed: u64,
) -> Result<(), String> {
    let config = SearchConfig {
        seed,
        max_generations: usize::MAX,
        max_evaluations: usize::MAX,
        operations: Vec::new(),
    };
    let search_start = Instant::now();
    let startup_seconds = Duration::from_nanos(now_ns() - journal.origin).as_secs_f64();
    let mut cache = evaluation_cache::load(journal, manifest, workload, catalogue)?;
    let cache_enabled = manifest["window"]["arm"] == "cached";
    let mut cache_seconds = if cache_enabled {
        search_start.elapsed().as_secs_f64()
    } else {
        0.0
    };
    let (space, starters) = catalogue.indexed();
    let mut exchanges = Exchanges {
        cv: Some(workload),
        ..Exchanges::default()
    };
    let report = optimise_bounded_distinct_observed(
        &space,
        &starters,
        &config,
        |graph| catalogue.id(graph).is_some(),
        |batch, lineage, generation| {
            let mut evaluated = BatchEvaluation::default();
            for (request, lineage) in batch.iter().zip(lineage) {
                let result = (|| {
                    let graph_id = catalogue
                        .id(&request.graph)
                        .ok_or("Submitted graph is absent from the catalogue")?;
                    journal.before_cutoff(
                        "admit",
                        json!({
                            "id": request.id, "graph_id": graph_id, "parent_id": lineage.parent_id,
                            "edit": lineage.edit, "generation": generation,
                        }),
                    )?;
                    let lookup_start = cache_enabled.then(Instant::now);
                    let cached = cache.remove(graph_id);
                    let (outcome, reply, round_trip, worker_seconds) = if let Some(mut hit) = cached
                    {
                        hit["id"] = json!(request.id);
                        let reply = EvaluationResult {
                            id: request.id,
                            fitness: Ok(hit["fitness"].as_f64().expect("validated cache fitness")),
                        };
                        let elapsed = lookup_start.expect("cached arm").elapsed().as_secs_f64();
                        cache_seconds += elapsed;
                        (hit, reply, json!(elapsed), json!(0.0))
                    } else {
                        if let Some(started) = lookup_start {
                            cache_seconds += started.elapsed().as_secs_f64();
                        }
                        let replies = exchanges.evaluate(
                            worker,
                            std::slice::from_ref(request),
                            manifest,
                            search_start,
                            false,
                        )?;
                        let mut replies = replies.into_iter();
                        let reply = replies
                            .next()
                            .filter(|_| replies.next().is_none())
                            .ok_or("Timed evaluator did not return exactly one outcome")?;
                        let outcome = exchanges
                            .observations
                            .remove(&request.id)
                            .and_then(|(result, _)| result)
                            .filter(|_| reply.id == request.id)
                            .ok_or("Timed evaluator returned an invalid outcome")?;
                        let timing = exchanges
                            .batches
                            .last()
                            .expect("recorded singleton exchange");
                        (
                            outcome,
                            reply,
                            timing["round_trip_seconds"].clone(),
                            timing["worker_seconds"].clone(),
                        )
                    };
                    let mut payload = json!({"id": request.id});
                    payload["result"] = outcome;
                    let payload_seq = journal.append(now_ns(), "payload", payload)?;
                    let completion = now_ns();
                    journal.append(
                        completion,
                        "outcome",
                        json!({
                            "id": request.id, "payload_seq": payload_seq,
                            "round_trip_seconds": round_trip,
                            "worker_seconds": worker_seconds,
                        }),
                    )?;
                    if !journal.cutoff.includes(completion) {
                        return Err(DEADLINE_REACHED.into());
                    }
                    Ok(reply)
                })();
                match result {
                    Ok(reply) => evaluated.results.push(reply),
                    Err(error) => {
                        evaluated.interruption = Some(error);
                        break;
                    }
                }
            }
            evaluated
        },
        |count| journal.before_cutoff("reuse", json!({"count": count})),
    )?;
    let search_seconds = search_start.elapsed().as_secs_f64();
    let (exchange_seconds, worker_seconds) =
        exchanges
            .batches
            .iter()
            .fold((0.0, 0.0), |(exchange, worker), batch| {
                let wall = batch["round_trip_seconds"].as_f64().unwrap();
                let child = batch["worker_seconds"]
                    .as_f64()
                    .unwrap_or_default()
                    .min(wall);
                (exchange + wall - child, worker + child)
            });
    let reason = if journal.exhausted() {
        "deadline"
    } else {
        stop_reason(&report.stop_reason)
    };
    let mut timings = json!({
        "startup_seconds": startup_seconds, "search_seconds": search_seconds,
        "exchange_seconds": exchange_seconds, "worker_seconds": worker_seconds,
        "evolution_seconds": (search_seconds - exchange_seconds - worker_seconds - cache_seconds).max(0.0),
    });
    if cache_enabled {
        timings["cache_seconds"] = json!(cache_seconds);
    }
    journal.event(
        "end",
        json!({"reason": reason, "interruption": report.interruption, "timings": timings}),
    )
}

pub fn fixture() -> Result<(), String> {
    let journal =
        Journal::from_env()?.ok_or("The timed fixture requires deadline and journal settings")?;
    journal.event("fixture", json!({"phase": "ready"}))?;
    loop {
        std::thread::park();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::BTreeMap;
    use std::fs;
    use std::process::Command;

    #[test]
    fn deadline_is_strict_for_admissions_and_inclusive_for_completions() {
        let cutoff = Deadline(now_ns());
        assert!(cutoff.admits(cutoff.0 - 1));
        assert!(!cutoff.admits(cutoff.0));
        assert!(cutoff.includes(cutoff.0));
        assert!(!cutoff.includes(cutoff.0 + 1));
        assert!(cutoff.clamp(Duration::from_secs(120)).is_err());
    }

    #[test]
    fn fifth_control_window_uses_the_paired_seed_and_continuous_90_seconds() {
        let dataset = json!("uci-cmc");
        let mut window = json!({"dataset": dataset, "arm": "rust", "trial": 10, "restart": 5,
                                "driver": "rust", "seed": 50, "time_budget_ns": 90_000_000_000_u64});
        assert_eq!(finalist_budget(&window, &dataset, 50), Some(90_000_000_000));
        assert_eq!(finalist_budget(&window, &dataset, 49), None);
        assert_eq!(
            finalist_budget(&window, &json!("uci-deterding-vowel"), 50),
            None
        );
        window["arm"] = json!("confirmation");
        assert_eq!(finalist_budget(&window, &dataset, 50), None);
        window["time_budget_ns"] = json!(TIME_BUDGET_NS);
        assert_eq!(finalist_budget(&window, &dataset, 50), Some(TIME_BUDGET_NS));
        window["driver"] = json!("golem");
        assert_eq!(finalist_budget(&window, &dataset, 50), None);
    }

    #[test]
    fn diversity_shared_window_has_its_own_profile_and_60_seconds() {
        let dataset = json!("uci-emg-gestures");
        let mut window = json!({"dataset": dataset, "arm": "shared", "trial": 10, "restart": 5,
                                "driver": "rust", "seed": 50, "time_budget_ns": TIME_BUDGET_NS});
        assert_eq!(finalist_budget(&window, &dataset, 50), Some(TIME_BUDGET_NS));
        window["arm"] = json!("confirmation");
        assert_eq!(finalist_budget(&window, &dataset, 50), None);
        window["arm"] = json!("rust");
        assert_eq!(finalist_budget(&window, &dataset, 50), None);
        window["time_budget_ns"] = json!(90_000_000_000_u64);
        assert_eq!(finalist_budget(&window, &dataset, 50), Some(90_000_000_000));

        let mut manifest =
            json!({"dataset_id": dataset, "suite_profile": "diversity_shortlisting"});
        assert!(finalist_window(None, &manifest, None).unwrap().is_none());
        assert!(finalist_window(None, &manifest, Some(50)).is_err());
        manifest["suite_profile"] = json!("finalist_confirmation");
        assert!(finalist_window(None, &manifest, None).is_err());
        manifest["suite_profile"] = Value::Null;
        assert!(finalist_window(None, &manifest, None).is_err());
    }

    #[test]
    fn gated_profiles_allow_only_a_shared_rust_window_at_60_seconds() {
        for (dataset, profile) in [
            (json!("uci-parkinsons-telemonitoring"), QUALITY_GATE_PROFILE),
            (json!("uci-wisdm-watch"), QUALITY_GATE_PROFILE),
            (json!("uci-movement-aal"), BLOCKED_PROMOTIONS_PROFILE),
            (
                json!("uci-uji-pen-characters-v2"),
                BLOCKED_PROMOTIONS_PROFILE,
            ),
        ] {
            let mut manifest = json!({"dataset_id": dataset, "suite_profile": profile});
            assert!(finalist_window(None, &manifest, None).unwrap().is_none());
            assert!(finalist_window(None, &manifest, Some(50)).is_err());
            manifest["suite_profile"] = json!("diversity_shortlisting");
            assert!(finalist_window(None, &manifest, None).is_err());

            let window = json!({"dataset": dataset, "arm": "shared", "trial": 10, "restart": 5,
                                "driver": "rust", "seed": 50, "time_budget_ns": TIME_BUDGET_NS});
            assert_eq!(finalist_budget(&window, &dataset, 50), Some(TIME_BUDGET_NS));
            assert_eq!(finalist_budget(&window, &dataset, 49), None);
            for (field, value) in [
                ("arm", json!("rust")),
                ("arm", json!("golem")),
                ("arm", json!("confirmation")),
                ("driver", json!("golem")),
                ("trial", json!(1)),
                ("restart", json!(4)),
                ("time_budget_ns", json!(90_000_000_000_u64)),
            ] {
                let mut changed = window.clone();
                changed[field] = value;
                assert_eq!(finalist_budget(&changed, &dataset, 50), None);
            }
        }
    }

    #[test]
    fn both_cache_arms_use_five_equal_60_second_windows() {
        let dataset = json!("uci-anuran-calls");
        for arm in ["rust", "cached"] {
            for restart in 1..=5 {
                let mut window = json!({
                    "dataset": dataset, "arm": arm, "trial": 1, "restart": restart,
                    "driver": "rust", "seed": restart, "time_budget_ns": TIME_BUDGET_NS,
                });
                assert_eq!(
                    finalist_budget(&window, &dataset, restart),
                    Some(TIME_BUDGET_NS)
                );
                window["time_budget_ns"] = json!(90_000_000_000_u64);
                assert_eq!(finalist_budget(&window, &dataset, restart), None);
                window["time_budget_ns"] = json!(TIME_BUDGET_NS);
                window["driver"] = json!("golem");
                assert_eq!(finalist_budget(&window, &dataset, restart), None);
            }
        }
    }

    #[test]
    fn singleton_exchange_preserves_results_when_a_late_generation_is_interrupted() {
        let origin = now_ns();
        let cutoff = Deadline(origin + TIME_BUDGET_NS);
        let path = std::env::temp_dir().join(format!(
            "irongolem-timed-test-{}-{origin}",
            std::process::id()
        ));
        let journal = Journal {
            file: File::create(&path).unwrap(),
            next_sequence: Cell::new(Some(0)),
            origin,
            cutoff,
        };
        let ids: Vec<_> = (0..66).map(|id| format!("graph-{id:02}")).collect();
        let graphs = ids
            .iter()
            .enumerate()
            .map(|(index, id)| {
                let mut graph = crate::graph("scaling", "logit");
                graph.nodes[1].params.insert("C".into(), json!(index + 1));
                (id.clone(), graph)
            })
            .collect::<BTreeMap<_, _>>();
        let catalogue = Catalogue {
            version: 1,
            ids: graphs
                .iter()
                .map(|(id, graph)| (serde_json::to_string(graph).unwrap(), id.clone()))
                .collect(),
            graphs,
            neighbors: ids
                .iter()
                .map(|id| {
                    (
                        id.clone(),
                        BTreeMap::from([(
                            "replacement".into(),
                            ids.iter().filter(|&other| other != id).cloned().collect(),
                        )]),
                    )
                })
                .collect(),
            starters: ids[..6].to_vec(),
        };
        let workload = cv::tests::workload();
        let mut command = Command::new("/bin/sh");
        command.args([
            "-c",
            r#"printf '%s\n' '{"kind":"ready","version":1,"manifest":{}}'; for response; do read line; printf '%s\n' "$response"; done; read line"#,
            "fake-worker",
        ]);
        for id in 0..62 {
            let mut outcome = cv::tests::result(&workload);
            outcome["id"] = json!(id);
            command.arg(json!({
                "kind": "evaluated", "request_id": id, "worker_seconds": 0.0, "results": [outcome],
            }).to_string());
        }
        let (mut worker, _) =
            Worker::launch(&mut command, Duration::from_secs(5), Some(cutoff)).unwrap();
        search(
            &journal,
            &mut worker,
            &json!({"n_classes": 3}),
            &workload,
            &catalogue,
            1,
        )
        .unwrap();
        let contents = fs::read_to_string(&path).unwrap();
        fs::remove_file(path).unwrap();
        let events: Vec<Value> = contents
            .lines()
            .map(|line| serde_json::from_str(line).unwrap())
            .collect();
        assert!(events
            .iter()
            .enumerate()
            .all(|(seq, event)| event["seq"] == seq));
        let admitted: Vec<_> = events
            .iter()
            .filter(|event| event["kind"] == "admit")
            .collect();
        let completed: Vec<_> = events
            .iter()
            .filter(|event| event["kind"] == "outcome")
            .collect();
        assert_eq!(admitted.len(), 63);
        assert_eq!(completed.len(), 62);
        assert_eq!(completed.last().unwrap()["id"], 61);
        for event in completed {
            let payload_seq = event["payload_seq"].as_u64().unwrap() as usize;
            let payload = &events[payload_seq];
            assert_eq!(event["seq"], payload_seq + 1);
            assert_eq!(payload["kind"], "payload");
            assert_eq!(payload["id"], event["id"]);
            assert_eq!(payload["result"]["id"], event["id"]);
            assert!(payload["at_ns"].as_u64() <= event["at_ns"].as_u64());
            assert!(event.get("result").is_none());
        }
        assert_eq!(admitted[62]["generation"], 10);
        assert!(admitted[6..]
            .iter()
            .all(|event| event["parent_id"].as_u64().unwrap() < event["id"].as_u64().unwrap()));
        assert_eq!(
            events
                .iter()
                .filter(|event| event["kind"] == "reuse")
                .count(),
            9
        );
        assert_eq!(events.last().unwrap()["reason"], "evaluator_interrupted");
    }
}
