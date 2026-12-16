use std::collections::HashMap;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};

use irongolem::golem::optimisers::{
    spea2_selection, CrossoverTypesEnum, EvoGraphOptimizer, Fitness, GPAlgorithmParameters,
    GenerationKeeper, GeneticRng, GraphGenerationParams, GraphRequirements, Individual,
    Inheritance, MultiObjFitness, MutationTypesEnum, Objective, ObjectiveEvaluate, OptHistory,
    ParetoFront, Selection, SelectionType,
};
use irongolem::{Golem, Graph, GraphDelegate, LinkedGraphNode};
use serde_json::Value;

fn reference() -> Value {
    let cases: Value = serde_json::from_str(include_str!(
        "../../../../benchmarks/014-native-multi-objective/data/reference.json"
    ))
    .unwrap();
    assert_eq!(cases["commit"], "2ee6d82b9e4846598020e39d5f052bef2669a7e7");
    assert_eq!(cases["version"], "0.5.0");
    cases
}

fn graph(name: &str) -> Arc<GraphDelegate> {
    Arc::new(GraphDelegate::new(LinkedGraphNode::from_name(name)))
}

fn multi(values: &[f64]) -> Fitness {
    Fitness::Multi(MultiObjFitness::new(values, None))
}

fn fitness(values: &Value) -> Fitness {
    multi(&serde_json::from_value::<Vec<f64>>(values.clone()).unwrap())
}

fn population(case: &Value, indices: &Value) -> Vec<Individual> {
    indices
        .as_array()
        .unwrap()
        .iter()
        .map(|index| {
            let i = index.as_u64().unwrap() as usize;
            let mut ind = Individual::with_uid(i.to_string(), graph(&i.to_string()));
            ind.set_fitness(fitness(&case["values"][i]));
            ind
        })
        .collect()
}

fn ids(population: &[Individual]) -> Vec<usize> {
    population.iter().map(|i| i.uid.parse().unwrap()).collect()
}

fn objective() -> Objective {
    Objective::multi_objective(
        HashMap::from([("loss".into(), "loss".into())]),
        HashMap::from([("complexity".into(), "complexity".into())]),
    )
}

#[test]
fn metric_positions_are_consistent_and_errors_are_not_scores() {
    let good = objective()
        .with_evaluator("complexity", Arc::new(|_| 1.0))
        .with_evaluator("loss", Arc::new(|_| 2.0));
    assert_eq!(good.get_info().metric_names, ["loss", "complexity"]);
    assert_eq!(good.evaluate(graph("x")).values(), [2.0, 1.0]);
    let group = |a: &str, b: &str| HashMap::from([(a.into(), a.into()), (b.into(), b.into())]);
    let metrics = Objective::multi_objective(group("z", "x"), group("b", "a"))
        .with_evaluator("b", Arc::new(|_| 4.0))
        .with_evaluator("z", Arc::new(|_| 2.0))
        .with_evaluator("x", Arc::new(|_| 1.0));
    assert_eq!(metrics.metric_names(), ["x", "z", "a", "b"]);
    assert!(!metrics.evaluate(graph("x")).is_valid());
    let metrics = metrics.with_evaluator("a", Arc::new(|_| 3.0));
    assert_eq!(metrics.evaluate(graph("x")).values(), [1., 2., 3., 4.]);
    for value in [f64::NAN, f64::INFINITY, f64::NEG_INFINITY] {
        let bad = good
            .clone()
            .with_evaluator("complexity", Arc::new(move |_| value));
        assert!(!bad.evaluate(graph("x")).is_valid());
        assert!(!multi(&[value, 1.0]).is_valid());
    }
    let collision = Objective::multi_objective(
        HashMap::from([("same".into(), "a".into())]),
        HashMap::from([("same".into(), "b".into())]),
    )
    .with_evaluator("same", Arc::new(|_| 1.0));
    assert!(!collision.evaluate(graph("x")).is_valid());
    assert!(!Objective::multi_objective(HashMap::new(), HashMap::new())
        .evaluate(graph("x"))
        .is_valid());
}

#[test]
fn weighted_dominance_requires_complete_finite_vectors() {
    for case in reference()["dominance"].as_array().unwrap() {
        assert_eq!(
            fitness(&case["left"]).dominates(&fitness(&case["right"])),
            case["expected"]
        );
    }
    let weighted = |a| MultiObjFitness::new(&[a, 2.0], Some(&[-1.0, 1.0]));
    assert!(weighted(4.0).dominates(&weighted(3.0)));
    assert!(!multi(&[1.0]).dominates(&multi(&[2.0, 3.0])));
    assert!(!MultiObjFitness::new(&[1.0, 2.0, 3.0], Some(&[1.0, 1.0])).is_valid());
    let mut m = weighted(5.0);
    m.set_values(&[1.0]);
    assert!(!m.is_valid());
    assert!(!MultiObjFitness::from_wvalues(vec![1.0, 2.0], vec![1.0]).is_valid());
}

fn check_archive(case: &Value, expected: &str) {
    let mut front = ParetoFront::new(case["capacity"].as_u64().unwrap() as usize);
    for (i, batch) in case["batches"].as_array().unwrap().iter().enumerate() {
        front.update(&population(case, batch));
        assert_eq!(
            case[expected][i],
            serde_json::json!(ids(&front.items)),
            "{} at batch {i}",
            case["name"]
        );
    }
}

#[test]
fn archive_matches_pinned_updates_and_compares_incoming_point_at_capacity() {
    let cases = reference();
    for case in cases["archives"].as_array().unwrap() {
        check_archive(case, "expected");
    }
    let cap = &cases["quirks"]["capacity"];
    assert_ne!(cap["corrected"], cap["expected"]);
    check_archive(cap, "corrected");
}

#[test]
fn keeper_and_direct_archive_apply_their_own_identity_rules() {
    let mut rows: Vec<_> = (0..3)
        .map(|id| {
            let mut item = Individual::with_uid(id.to_string(), graph("same"));
            item.set_fitness(multi(&[1., 2.]));
            item.set_native_generation(usize::from(id == 2));
            item
        })
        .collect();
    rows.push(Individual::new(graph("missing")));
    rows.push(Individual::with_fitness(
        graph("bad"),
        multi(&[0., f64::NAN]),
    ));
    rows.push(Individual::with_fitness(graph("short"), multi(&[0.])));
    let mut front = ParetoFront::new(0);
    front.update(&rows);
    assert_eq!(ids(&front.items), [2, 1, 0]);
    let mut keeper = GenerationKeeper::with_keep_n_best(Some(objective()), 2);
    keeper.append(&rows);
    assert_eq!(ids(&keeper.best_individuals()), [2, 0]);
    let mut keeper = GenerationKeeper::with_keep_n_best(Some(objective()), 1);
    let crowd = (0..8)
        .rev()
        .map(|i| {
            Individual::with_fitness(graph(&i.to_string()), multi(&[i as f64, (8 - i) as f64]))
        })
        .collect();
    keeper.append(&crowd);
    assert_eq!(
        keeper
            .best_individuals()
            .iter()
            .map(|i| i.fitness.values()[0])
            .collect::<Vec<_>>(),
        [0., 1., 2., 3., 4.]
    );
}

fn survivors(case: &Value) -> Value {
    let rows = population(case, &case["input"]);
    serde_json::json!(ids(&spea2_selection(
        rows,
        case["target"].as_u64().unwrap() as usize,
        &GeneticRng::seeded(42)
    )))
}

#[test]
fn spea2_matches_pinned_survivors_and_uses_all_neighbors() {
    let cases = reference();
    for case in cases["selection"].as_array().unwrap() {
        assert_eq!(survivors(case), case["expected"], "{}", case["name"]);
    }
    let density = &cases["quirks"]["density"];
    assert_ne!(density["corrected"], density["expected"]);
    assert_eq!(survivors(density), density["corrected"]);
    for case in cases["steady_state"].as_array().unwrap() {
        let target = case["target"].as_u64().unwrap() as usize;
        let selector = Selection::new(
            GPAlgorithmParameters::new(target).with_multi_objective(true),
            GraphRequirements::default(),
        );
        let next = Inheritance::SteadyState.select(
            &population(case, &case["parents"]),
            population(case, &case["offspring"]),
            target,
            &selector,
        );
        assert_eq!(serde_json::json!(ids(&next)), case["expected"]);
    }
}

#[test]
fn selection_rejects_bad_scores_and_handles_zero_and_large_targets() {
    let rng = GeneticRng::seeded(42);
    let case = &reference()["selection"][0];
    let mut candidates = population(case, &case["input"]);
    assert!(spea2_selection(candidates.clone(), 0, &rng).is_empty());
    candidates[2].fitness = Fitness::Invalid;
    candidates[3].fitness = multi(&[f64::INFINITY, 0.]);
    candidates[4].fitness = multi(&[1.]);
    assert_eq!(ids(&spea2_selection(candidates, 10, &rng)), [0, 1]);
}

fn index(graph: &GraphDelegate) -> usize {
    graph.nodes()[0]
        .read()
        .unwrap()
        .content
        .name
        .parse()
        .unwrap()
}

fn labels(rows: &[Individual]) -> Vec<usize> {
    rows.iter().map(|i| index(&i.graph)).collect()
}

fn native_objective(calls: Arc<Mutex<Vec<usize>>>) -> Objective {
    let values: Vec<[f64; 2]> =
        serde_json::from_value(reference()["evolution"]["values"].clone()).unwrap();
    let loss = values.clone();
    objective()
        .with_fallible_evaluator("loss", move |graph| {
            let label = index(&graph);
            calls.lock().unwrap().push(label);
            loss.get(label)
                .map(|pair| pair[0])
                .ok_or("evaluation failed")
        })
        .with_evaluator(
            "complexity",
            Arc::new(move |graph| values[index(&graph)][1]),
        )
}

fn options() -> GPAlgorithmParameters {
    GPAlgorithmParameters::new(6)
        .with_random_seed(42)
        .with_mutation_types(vec![MutationTypesEnum::SingleChange])
        .with_mutation_prob(1.0)
        .with_crossover_prob(0.0)
        .with_inheritance(Inheritance::SteadyState)
}

fn optimizer(obj: Objective, jobs: i32, history: bool) -> EvoGraphOptimizer {
    let req = GraphRequirements {
        num_of_generations: Some(1),
        keep_n_best: 2,
        n_jobs: jobs,
        keep_history: history,
        ..GraphRequirements::default()
    };
    EvoGraphOptimizer::new(
        obj,
        Some((0..6).map(|i| graph(&i.to_string())).collect()),
        req,
        GraphGenerationParams::new((6..12).map(|i| i.to_string()).collect()),
        options(),
    )
}

#[test]
fn public_optimizer_matches_a_live_generation_and_roundtrips_history() {
    let expected = &reference()["evolution"];
    for (jobs, history) in [(1, true), (2, true), (1, false)] {
        let calls = Arc::new(Mutex::new(Vec::new()));
        let obj = native_objective(calls.clone());
        let mut opt = optimizer(obj.clone(), jobs, history);
        let choices = opt
            .optimise_individuals(&ObjectiveEvaluate::new(obj))
            .unwrap();
        let mut evaluated = calls.lock().unwrap().clone();
        if jobs > 1 {
            evaluated.sort_unstable();
        }
        assert_eq!(evaluated, (0..12).collect::<Vec<_>>());
        assert_eq!(serde_json::json!(labels(&choices)), expected["front"]);
        for item in &choices {
            let label = index(&item.graph);
            assert_eq!(item.fitness, fitness(&expected["values"][label]));
            assert_eq!(item.native_generation, Some(usize::from(label >= 6)));
            if label >= 6 {
                let parents = item.parents();
                assert_eq!(parents.len(), 1);
                assert_eq!(index(&parents[0].graph), label - 6);
            }
        }
        if !history {
            assert!(opt.history().is_none());
            continue;
        }
        let history = opt.history().unwrap();
        assert_eq!(
            history.objective.as_ref().unwrap().metric_names,
            ["loss", "complexity"]
        );
        assert_eq!(history.generations.len(), 3);
        assert_eq!(history.archive_history.len(), 3);
        assert_eq!(
            serde_json::json!(labels(&history.generations[0].individuals)),
            expected["initial"]
        );
        assert_eq!(
            serde_json::json!(labels(&history.generations[1].individuals)),
            expected["survivors"]
        );
        let choice_ids: Vec<_> = choices.iter().map(|i| i.uid.clone()).collect();
        assert_eq!(history.archive_history[1], choice_ids);
        assert_eq!(history.archive_history[2], choice_ids);
        let reloaded = OptHistory::load(&history.save(None, false).unwrap()).unwrap();
        assert_eq!(reloaded.archive_history, history.archive_history);
        assert_eq!(
            reloaded.historical_fitness_multi(),
            history.historical_fitness_multi()
        );
        assert_eq!(
            labels(&reloaded.final_choices().unwrap().individuals),
            labels(&choices)
        );
    }
}

#[test]
fn facade_exposes_the_same_scored_and_graph_only_choices() {
    let run = || {
        let mut facade = Golem::new(
            None,
            Some(5),
            1,
            Some((0..6).map(|i| (*graph(&i.to_string())).clone()).collect()),
            native_objective(Arc::default()),
            Some(6),
            vec![MutationTypesEnum::SingleChange],
            vec![CrossoverTypesEnum::None],
            (6..12).map(|i| i.to_string()).collect(),
        )
        .unwrap();
        assert!(matches!(
            facade.gp_algorithm_parameters.selection_types.as_slice(),
            [SelectionType::Spea2]
        ));
        facade.gp_algorithm_parameters = options();
        facade.graph_requirements.num_of_generations = Some(1);
        facade.graph_requirements.keep_n_best = 2;
        facade
    };
    let scored = run().optimise_individuals().unwrap();
    assert_eq!(
        serde_json::json!(labels(&scored)),
        reference()["evolution"]["front"]
    );
    let plain = run().optimise().unwrap();
    assert_eq!(
        plain.iter().map(|g| index(g)).collect::<Vec<_>>(),
        labels(&scored)
    );
}

#[test]
fn invalid_metrics_cannot_win_or_start_an_empty_search() {
    let obj = native_objective(Arc::default());
    let config = GraphRequirements {
        num_of_generations: Some(0),
        ..Default::default()
    };
    let run = |names: &[&str]| {
        EvoGraphOptimizer::new(
            obj.clone(),
            Some(names.iter().map(|name| graph(name)).collect()),
            config.clone(),
            GraphGenerationParams::new(vec![]),
            GPAlgorithmParameters::new(names.len()),
        )
    };
    let evaluator = ObjectiveEvaluate::new(obj.clone());
    let partial = run(&["0", "12", "2"])
        .optimise_individuals(&evaluator)
        .unwrap();
    assert_eq!(labels(&partial), [0, 2]);
    assert!(run(&["12", "13"]).optimise(&evaluator).is_err());
    let wrong = Objective::new(HashMap::from([("loss".to_string(), "loss".to_string())]));
    assert!(run(&["0"])
        .optimise(&ObjectiveEvaluate::new(wrong))
        .is_err());
}

#[test]
fn strictly_better_scores_take_precedence_over_approximate_equality() {
    let candidate = |cost| Individual::with_fitness(graph("same"), multi(&[cost, 2.0]));
    let mut keeper = GenerationKeeper::new(Some(objective()));
    keeper.append(&vec![candidate(1.000000001)]);
    keeper.append(&vec![candidate(1.)]);
    assert_eq!(keeper.best_individuals().len(), 1);
    assert_eq!(keeper.best_individuals()[0].fitness.values(), [1., 2.]);
    assert!(keeper.is_quality_improved());
    assert!(!keeper.is_complexity_improved());
}

#[test]
fn failed_metrics_are_evaluated_once_with_either_dispatcher() {
    for jobs in [1, 2] {
        let calls = Arc::new(AtomicUsize::new(0));
        let counted = calls.clone();
        let obj = objective()
            .with_fallible_evaluator("loss", move |_| {
                counted.fetch_add(1, Ordering::SeqCst);
                Err("invalid score")
            })
            .with_evaluator("complexity", Arc::new(|_| panic!("loss failed")));
        let mut opt = optimizer(obj.clone(), jobs, true);
        assert!(opt.optimise(&ObjectiveEvaluate::new(obj)).is_err());
        assert_eq!(calls.load(Ordering::SeqCst), 6);
    }
}

#[test]
fn selector_defaults_follow_the_objective_and_preserve_explicit_choices() {
    let configured = |obj, params| {
        EvoGraphOptimizer::new(
            obj,
            Some(vec![graph("0")]),
            GraphRequirements::default(),
            GraphGenerationParams::new(vec!["1".into()]),
            params,
        )
        .populational
        .base
        .graph_optimizer_params
    };
    let params = configured(objective(), options().with_multi_objective(false));
    assert!(matches!(
        params.selection_types.as_slice(),
        [SelectionType::Spea2]
    ));
    let params = configured(
        Objective::new(HashMap::new()),
        options().with_multi_objective(true),
    );
    assert!(matches!(
        params.selection_types.as_slice(),
        [SelectionType::Tournament]
    ));
    let params = configured(
        objective(),
        options().with_selection_types(vec![SelectionType::Tournament]),
    );
    assert!(matches!(
        params.selection_types.as_slice(),
        [SelectionType::Tournament]
    ));
}

#[test]
fn explicit_spea2_can_still_rank_scalar_fitness() {
    let rows = [4., 1., 3., 2.]
        .into_iter()
        .map(|score| {
            Individual::with_fitness(
                graph("a"),
                irongolem::golem::optimisers::to_fitness(&[score], false),
            )
        })
        .collect();
    let selected = spea2_selection(rows, 2, &GeneticRng::seeded(42));
    assert_eq!(
        selected
            .iter()
            .map(|ind| ind.fitness.values()[0])
            .collect::<Vec<_>>(),
        [1., 2.]
    );
}

#[test]
fn second_run_does_not_mix_archives_or_evaluations() {
    let calls = Arc::new(Mutex::new(Vec::new()));
    let obj = native_objective(calls.clone());
    let mut opt = optimizer(obj.clone(), 1, true);
    let eval = ObjectiveEvaluate::new(obj);
    let first = opt.optimise(&eval).unwrap();
    let stored = opt.populational.best_individuals();
    assert_eq!(
        first.iter().map(|g| index(g)).collect::<Vec<_>>(),
        labels(&stored)
    );
    assert!(opt.optimise_individuals(&eval).is_err());
    assert_eq!(calls.lock().unwrap().len(), 12);
    assert_eq!(opt.history().unwrap().generations.len(), 3);
}

#[test]
fn archive_matches_pairwise_dominance_after_each_batch_in_either_order() {
    // Includes ties in each coordinate, duplicate vectors and multiple trade-offs.
    let scores: Vec<_> = (0..80)
        .map(|i| [(i * 5) % 9, (i * 3) % 8, (i + 2) % 6])
        .collect();
    for reverse in [false, true] {
        let mut order: Vec<_> = (0..scores.len()).collect();
        if reverse {
            order.reverse();
        }
        let mut front = ParetoFront::new(0);
        let mut seen = Vec::new();
        for batch in order.chunks(4) {
            let population = batch
                .iter()
                .map(|&i| {
                    let mut ind = Individual::with_uid(i.to_string(), graph(&i.to_string()));
                    ind.set_fitness(multi(&scores[i].map(|v| v as f64)));
                    ind
                })
                .collect();
            front.update(&population);
            seen.extend_from_slice(batch);
            let mut expected: Vec<_> = seen
                .iter()
                .copied()
                .filter(|&i| {
                    !seen.iter().any(|&j| {
                        scores[j] != scores[i] && (0..3).all(|k| scores[j][k] <= scores[i][k])
                    })
                })
                .collect();
            let mut actual = ids(&front.items);
            assert!(actual.windows(2).all(|w| scores[w[0]] <= scores[w[1]]));
            expected.sort_unstable();
            actual.sort_unstable();
            assert_eq!(actual, expected);
        }
    }
}

#[test]
fn generational_replacement_still_returns_historical_tradeoffs() {
    let calls = Arc::new(Mutex::new(Vec::new()));
    let obj = native_objective(calls.clone());
    let mut opt = EvoGraphOptimizer::new(
        obj.clone(),
        Some((0..6).map(|i| graph(&i.to_string())).collect()),
        GraphRequirements {
            num_of_generations: Some(1),
            keep_n_best: 2,
            ..Default::default()
        },
        GraphGenerationParams::new((6..12).map(|i| i.to_string()).collect()),
        options().with_inheritance(Inheritance::Generational),
    );
    let choices = opt
        .optimise_individuals(&ObjectiveEvaluate::new(obj))
        .unwrap();
    assert_eq!(calls.lock().unwrap().len(), 12);
    assert_eq!(
        labels(&opt.history().unwrap().generations[1].individuals),
        [6, 7, 8, 9, 10, 11]
    );
    assert_eq!(
        serde_json::json!(labels(&choices)),
        reference()["evolution"]["front"]
    );
}

mod batched_multi;
