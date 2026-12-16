use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::Duration;

use serde::Deserialize;
use serde_json::{json, Value};

use super::{finalist_budget, Catalogue, Journal, CROSS_RESTART_CACHE_PROFILE, TIME_BUDGET_NS};
use crate::cv;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Predecessor {
    path: PathBuf,
    sha256: String,
    restart: u64,
}

fn is_sha256(value: &str) -> bool {
    value.len() == 64
        && value
            .bytes()
            .all(|byte| matches!(byte, b'0'..=b'9' | b'a'..=b'f'))
}

pub(super) fn load(
    journal: &Journal,
    manifest: &Value,
    workload: &cv::Workload,
    catalogue: &Catalogue,
) -> Result<HashMap<String, Value>, String> {
    let mut cache = HashMap::new();
    if manifest["suite_profile"] != CROSS_RESTART_CACHE_PROFILE {
        return Ok(cache);
    }

    let directory =
        PathBuf::from(std::env::var_os("IRONGOLEM_TIMED_DIR").ok_or("Missing timed directory")?);
    let dataset_root = directory
        .ancestors()
        .nth(2)
        .ok_or("Missing cache dataset directory")?;
    let inputs: Value = read_json(&directory.join("run-inputs.json"))?;
    let references: Vec<Predecessor> = serde_json::from_value(inputs["cache_sources"].clone())
        .map_err(|error| format!("Invalid cache predecessors: {error}"))?;
    let window = &manifest["window"];
    let trial = window["trial"].as_u64().ok_or("Missing current trial")?;
    let restart = window["restart"]
        .as_u64()
        .ok_or("Missing current restart")?;
    let mut previous = 0;
    for source in references {
        journal.cutoff.clamp(Duration::MAX)?;
        let expected = dataset_root
            .join("runs")
            .join(format!("cached-{trial:02}-{}.json", source.restart));
        if window["arm"] != "cached"
            || !(previous < source.restart && source.restart < restart)
            || source.path != expected
            || source.path.canonicalize().ok().as_ref() != Some(&source.path)
            || !is_sha256(&source.sha256)
        {
            return Err("Invalid cache predecessor identity".into());
        }
        previous = source.restart;
        let mut run = read_json(&source.path)?;
        let timing = &run["timed"];
        let origin = timing["origin_ns"].as_u64().ok_or("Missing cache origin")?;
        let cutoff = timing["deadline_ns"]
            .as_u64()
            .ok_or("Missing cache cutoff")?;
        if timing["valid"] != true
            || timing["ready"] != true
            || timing["group_gone"] != true
            || timing["finished_ns"]
                .as_u64()
                .is_none_or(|ts| ts > journal.origin)
            || cutoff.checked_sub(origin) != Some(TIME_BUDGET_NS)
            || run["implementation"] != "rust"
            || !matches_workload(&run["manifest"], manifest, source.restart)
        {
            return Err("Cache predecessor differs from the current workload".into());
        }
        for row in run["evaluations"]
            .as_array_mut()
            .ok_or("Missing cache evaluations")?
        {
            journal.cutoff.clamp(Duration::MAX)?;
            if row.get("fitness").is_none() || row.get("cache_source").is_some() {
                continue;
            }
            let graph_id = row["graph_id"].as_str().ok_or("Missing cached graph ID")?;
            if cache.contains_key(graph_id) {
                continue;
            }
            let admitted = row["admitted_ns"]
                .as_u64()
                .ok_or("Missing cached admission")?;
            let completed = row["completed_ns"]
                .as_u64()
                .ok_or("Missing cached completion")?;
            let graph = catalogue
                .graphs
                .get(graph_id)
                .ok_or("Unknown cached graph")?;
            if admitted < origin
                || admitted >= cutoff
                || completed < admitted
                || completed > cutoff
                || row["graph"] != json!(graph)
            {
                return Err("Invalid cache evaluation provenance".into());
            }
            let graph_id = graph_id.to_owned();
            cache.insert(graph_id, result_for_hit(row, source.restart, workload)?);
        }
    }
    Ok(cache)
}

fn read_json(path: &Path) -> Result<Value, String> {
    let bytes =
        fs::read(path).map_err(|error| format!("Could not read {}: {error}", path.display()))?;
    serde_json::from_slice(&bytes)
        .map_err(|error| format!("Invalid cache record {}: {error}", path.display()))
}

fn matches_workload(earlier: &Value, current: &Value, restart: u64) -> bool {
    let (Some(earlier_fields), Some(current_fields)) = (earlier.as_object(), current.as_object())
    else {
        return false;
    };
    let earlier_window = &earlier["window"];
    let Some(seed) = earlier["search_seed"].as_u64() else {
        return false;
    };
    earlier_window["restart"] == restart
        && earlier_window["trial"] == current["window"]["trial"]
        && earlier_window["arm"] == "cached"
        && finalist_budget(earlier_window, &current["dataset_id"], seed) == Some(TIME_BUDGET_NS)
        && earlier_fields.len() == current_fields.len()
        && earlier_fields.iter().all(|(name, value)| {
            matches!(name.as_str(), "window" | "search_seed")
                || current_fields.get(name) == Some(value)
        })
}

fn result_for_hit(row: &mut Value, restart: u64, workload: &cv::Workload) -> Result<Value, String> {
    workload.validate_outcome(row)?;
    if row["id"].as_u64().is_none()
        || row["payload_sha256"]
            .as_str()
            .is_none_or(|sha| !is_sha256(sha))
    {
        return Err("Missing cache evaluation identity".into());
    }
    let mut folds = row["folds"].take();
    for fold in folds.as_array_mut().expect("validated folds") {
        fold["root_fit_invoked"] = json!(false);
        fold["fit_started"] = json!(false);
        fold["fit_completed"] = json!(false);
        fold["node_fits"] = json!(0);
        fold["node_predictions"] = json!(0);
        fold["fit_seconds"] = json!(0.0);
        fold["score_seconds"] = json!(0.0);
        fold["evaluation_other_seconds"] = json!(0.0);
    }
    Ok(json!({
        "id": row["id"], "folds": folds, "fitness": row["fitness"],
        "charged_slots": 0, "node_fits": 0,
        "fit_seconds": 0.0, "score_seconds": 0.0, "evaluation_other_seconds": 0.0,
        "cache_source": {
            "id": row["id"], "restart": restart, "payload_sha256": row["payload_sha256"],
        },
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_hit_keeps_the_measured_score_and_predictions_without_recording_fit_work() {
        let workload = cv::tests::workload();
        let mut source = cv::tests::result(&workload);
        source["id"] = json!(19);
        source["payload_sha256"] = json!("a".repeat(64));
        source["fitness"] = json!(-0.9317292281383386);
        let original = source.clone();
        let hit = result_for_hit(&mut source, 2, &workload).unwrap();
        assert_eq!(hit["fitness"], original["fitness"]);
        assert_eq!(hit["charged_slots"], 0);
        assert_eq!(hit["node_fits"], 0);
        assert_eq!(
            hit["cache_source"],
            json!({
                "restart": 2, "id": 19, "payload_sha256": original["payload_sha256"],
            })
        );
        for (original, reused) in original["folds"]
            .as_array()
            .unwrap()
            .iter()
            .zip(hit["folds"].as_array().unwrap())
        {
            for name in ["labels", "status", "score_rows_sha256", "fit_rows_sha256"] {
                assert_eq!(reused[name], original[name]);
            }
            assert_eq!(reused["root_fit_invoked"], false);
            assert_eq!(reused["node_fits"], 0);
            assert_eq!(reused["node_predictions"], 0);
            assert_eq!(reused["fit_seconds"], 0.0);
            assert_eq!(reused["score_seconds"], 0.0);
        }
        let mut invalid = original;
        invalid["folds"][0]["score_rows_sha256"] = json!("other-workload");
        assert!(result_for_hit(&mut invalid, 2, &workload).is_err());
    }

    #[test]
    fn predecessor_must_match_the_workload_and_the_cached_window() {
        let mut current = json!({
            "dataset_id": "uci-anuran-calls", "folds_sha256": "same-folds", "fit_seed": 42,
            "search_seed": 3,
            "window": {
                "dataset": "uci-anuran-calls", "arm": "cached", "driver": "rust",
                "restart": 3, "trial": 1, "seed": 3, "time_budget_ns": TIME_BUDGET_NS,
            },
        });
        let mut earlier = current.clone();
        earlier["search_seed"] = json!(2);
        earlier["window"]["seed"] = json!(2);
        earlier["window"]["restart"] = json!(2);
        assert!(matches_workload(&earlier, &current, 2));
        assert!(!matches_workload(&earlier, &current, 1));
        current["folds_sha256"] = json!("changed-folds");
        assert!(!matches_workload(&earlier, &current, 2));
        earlier["folds_sha256"] = current["folds_sha256"].clone();
        earlier["window"]["arm"] = json!("rust");
        assert!(!matches_workload(&earlier, &current, 2));
    }
}
