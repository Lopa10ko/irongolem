use std::fs;
use std::path::Path;
use std::time::Duration;

use serde::Deserialize;
use serde_json::{json, Value};

pub const FOLD_COUNT: usize = 5;
pub const FIT_BUDGET: usize = 300;
pub const REQUEST_DEADLINE: Duration = Duration::from_secs(120);
pub const CATALOGUE_SHA256: &str =
    "bd0afb95942f9339d20b9603f7fb3e3520710ae6890ffc6b602f54f15baf5092";

#[derive(Deserialize)]
struct Assignment {
    dataset: String,
    test: Vec<u64>,
    validation_folds: Vec<Vec<u64>>,
}

#[derive(Deserialize)]
struct Fold {
    fold: usize,
    fit_rows_sha256: String,
    score_rows_sha256: String,
    score_rows: Vec<u64>,
}

#[derive(Deserialize)]
#[serde(rename_all = "snake_case")]
enum FoldStatus {
    Scored,
    Failed,
    Skipped,
}

#[derive(Deserialize)]
struct FoldResult {
    fold: usize,
    fit_rows_sha256: String,
    score_rows_sha256: String,
    status: FoldStatus,
    root_fit_invoked: bool,
    node_fits: u64,
    labels: Option<Vec<u64>>,
}

pub struct Workload {
    folds: Vec<Fold>,
    classes: u64,
}

impl Workload {
    pub fn from_manifest(manifest: &Value, path: &Path) -> Result<Self, String> {
        let bytes = fs::read(path).map_err(|error| error.to_string())?;
        let assignment: Assignment =
            serde_json::from_slice(&bytes).map_err(|error| error.to_string())?;
        let folds: Vec<Fold> = serde_json::from_value(manifest["cv_folds"].clone())
            .map_err(|error| error.to_string())?;
        let classes = manifest["n_classes"]
            .as_u64()
            .ok_or("Missing class count")?;
        if manifest["profile"] != "branching_cv"
            || manifest["dataset_id"] != assignment.dataset
            || manifest["splits"]["test"] != json!(assignment.test)
            || (!crate::timed::timed_profile(manifest) && manifest["fit_budget"] != FIT_BUDGET)
            || manifest["catalogue_sha256"] != CATALOGUE_SHA256
            || manifest["folds_sha256"]
                .as_str()
                .is_none_or(|value| value.len() != 64)
            || assignment.validation_folds.len() != FOLD_COUNT
            || folds.len() != FOLD_COUNT
        {
            return Err("FEDOT worker supplied an unexpected CV workload".into());
        }
        let mut development = Vec::new();
        for (index, (fold, rows)) in folds.iter().zip(&assignment.validation_folds).enumerate() {
            if fold.fold != index
                || fold.score_rows != *rows
                || rows.is_empty()
                || !rows.windows(2).all(|pair| pair[0] < pair[1])
                || fold.fit_rows_sha256.len() != 64
                || fold.score_rows_sha256.len() != 64
            {
                return Err(format!("FEDOT worker supplied invalid CV fold {index}"));
            }
            development.extend_from_slice(rows);
        }
        development.sort_unstable();
        if manifest["splits"]["development"] != json!(development)
            || !development.windows(2).all(|pair| pair[0] < pair[1])
        {
            return Err("CV scoring folds do not partition development".into());
        }
        Ok(Self { folds, classes })
    }

    pub fn max_submissions(&self, budget: usize) -> usize {
        budget.min(FIT_BUDGET) / self.folds.len()
    }

    pub fn validate_outcome(&self, result: &Value) -> Result<(), String> {
        let folds: Vec<FoldResult> = serde_json::from_value(result["folds"].clone())
            .map_err(|error| format!("Invalid fold result: {error}"))?;
        if result["charged_slots"] != FOLD_COUNT || folds.len() != FOLD_COUNT {
            return Err("The evaluator must return five charged slots".into());
        }
        let mut scored = 0;
        for (slot, expected) in folds.iter().zip(&self.folds) {
            if slot.fold != expected.fold
                || slot.fit_rows_sha256 != expected.fit_rows_sha256
                || slot.score_rows_sha256 != expected.score_rows_sha256
            {
                return Err("CV fold IDs or row assignments differ from the request".into());
            }
            match slot.status {
                FoldStatus::Scored => {
                    let labels = slot.labels.as_deref().ok_or("Missing fold predictions")?;
                    if !slot.root_fit_invoked
                        || slot.node_fits == 0
                        || labels.len() != expected.score_rows.len()
                        || labels.iter().any(|label| *label >= self.classes)
                    {
                        return Err("Invalid successful fold predictions".into());
                    }
                    scored += 1;
                }
                FoldStatus::Failed if slot.labels.is_none() => {}
                FoldStatus::Skipped
                    if slot.labels.is_none() && !slot.root_fit_invoked && slot.node_fits == 0 => {}
                _ => return Err("Inconsistent failed fold outcome".into()),
            }
        }
        match (
            result["fitness"].as_f64(),
            result["error"]["message"].as_str(),
        ) {
            (Some(fitness), None) if scored == FOLD_COUNT && (-1.0..=0.0).contains(&fitness) => {
                Ok(())
            }
            (None, Some(_)) if result.get("fitness").is_none() => Ok(()),
            _ => Err("Invalid pooled CV outcome".into()),
        }
    }
}

pub fn interrupted_folds() -> Value {
    json!((0..FOLD_COUNT)
        .map(|fold| json!({"fold": fold, "status": "interrupted", "root_fit_invoked": null}))
        .collect::<Vec<_>>())
}

pub fn add_work_counts(counts: &mut Value, entries: &[Value]) {
    let slots = entries
        .iter()
        .flat_map(|entry| entry["folds"].as_array().into_iter().flatten());
    let (charged, invoked, unknown) = slots.fold((0, 0, 0), |(charged, invoked, unknown), slot| {
        (
            charged + 1,
            invoked + usize::from(slot["root_fit_invoked"] == true),
            unknown + usize::from(slot["root_fit_invoked"].is_null()),
        )
    });
    counts["charged_slots"] = json!(charged);
    counts["root_fit_invocations"] = json!(invoked);
    counts["unknown_root_fits"] = json!(unknown);
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    use irongolem::golem::optimisers::genetic::{
        optimise_bounded_with_mutation, EvaluationResult, MutationProposal, SearchConfig,
        StopReason,
    };

    pub(crate) fn workload() -> Workload {
        Workload {
            classes: 3,
            folds: (0..FOLD_COUNT)
                .map(|fold| Fold {
                    fold,
                    fit_rows_sha256: format!("fit-{fold}"),
                    score_rows_sha256: format!("score-{fold}"),
                    score_rows: vec![fold as u64],
                })
                .collect(),
        }
    }

    pub(crate) fn result(workload: &Workload) -> Value {
        let folds: Vec<_> = workload
            .folds
            .iter()
            .map(|fold| {
                json!({
                    "fold": fold.fold,
                    "fit_rows_sha256": fold.fit_rows_sha256,
                    "score_rows_sha256": fold.score_rows_sha256,
                    "status": "scored", "labels": [0], "node_fits": 2, "root_fit_invoked": true,
                })
            })
            .collect();
        json!({"charged_slots": FOLD_COUNT, "folds": folds, "fitness": 0.0})
    }

    #[test]
    fn bounded_search_reserves_whole_individuals_and_counts_fits() {
        let workload = workload();
        for (budget, expected) in [(300, 300), (299, 295), (4, 0)] {
            let starting = vec![crate::graph("scaling", "logit"); 6];
            let config = SearchConfig {
                seed: 1,
                max_generations: 9,
                max_evaluations: workload.max_submissions(budget),
                operations: Vec::new(),
            };
            let mut rows = Vec::new();
            let report = optimise_bounded_with_mutation(
                &starting,
                &config,
                |_| true,
                |graph, _| {
                    Ok(Some(MutationProposal {
                        graph: graph.clone(),
                        edit: None,
                    }))
                },
                |requests| {
                    Ok(requests
                        .iter()
                        .map(|request| {
                            let outcome = result(&workload);
                            workload.validate_outcome(&outcome).unwrap();
                            rows.push(outcome);
                            EvaluationResult {
                                id: request.id,
                                fitness: Ok(0.0),
                            }
                        })
                        .collect())
                },
            );
            let mut counts = json!({});
            add_work_counts(&mut counts, &rows);
            assert_eq!(report.counts.attempted, expected / FOLD_COUNT);
            assert_eq!(counts["charged_slots"], expected);
            assert_eq!(counts["root_fit_invocations"], expected);
            assert_eq!(report.stop_reason, StopReason::EvaluationLimit);
            assert!(report.evolution_steps <= 9);
        }
    }

    #[test]
    fn bad_fold_reply_cannot_score_and_lost_reply_keeps_unknown_fits() {
        let workload = workload();
        let mut outcome = result(&workload);
        outcome["folds"][1]["score_rows_sha256"] = json!("wrong");
        assert!(workload.validate_outcome(&outcome).is_err());
        let mut counts = json!({});
        add_work_counts(&mut counts, &[json!({"folds": interrupted_folds()})]);
        assert_eq!(counts["charged_slots"], FOLD_COUNT);
        assert_eq!(counts["root_fit_invocations"], 0);
        assert_eq!(counts["unknown_root_fits"], FOLD_COUNT);
    }
}
