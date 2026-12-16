use super::*;
use irongolem::golem::optimisers::{
    BatchCounts, MultiObjectiveBatch, MultiObjectiveCache, MultiObjectiveEvaluator,
    MultiObjectiveResult,
};

fn check_trace(opt: &EvoGraphOptimizer, choices: &[Individual]) {
    let expected = &reference()["evolution"];
    assert_eq!(serde_json::json!(labels(choices)), expected["front"]);
    for choice in choices {
        let i = index(&choice.graph);
        assert_eq!(
            choice.fitness.values(),
            fitness(&expected["values"][i]).values()
        );
        assert_eq!(choice.native_generation, Some(usize::from(i >= 6)));
        if i >= 6 {
            assert_eq!(index(&choice.parents()[0].graph), i - 6);
        }
    }
    let Some(history) = opt.history() else { return };
    assert_eq!(history.generations.len(), 3);
    assert_eq!(
        serde_json::json!(labels(&history.generations[1].individuals)),
        expected["survivors"]
    );
    let ids = choices.iter().map(|i| i.uid.clone()).collect::<Vec<_>>();
    assert_eq!(history.archive_history[1], ids);
    let reloaded = OptHistory::load(&history.save(None, false).unwrap()).unwrap();
    assert_eq!(reloaded.archive_history, history.archive_history);
    assert_eq!(
        reloaded.historical_fitness_multi(),
        history.historical_fitness_multi()
    );
    assert_eq!(
        labels(&reloaded.final_choices().unwrap().individuals),
        labels(choices)
    );
}

#[test]
fn cpu_chunks_replay_the_pinned_generation() {
    for (workers, limit, history, batches) in [(1, 4, true, 4), (2, 6, true, 2), (2, 1, false, 12)]
    {
        let calls = Arc::new(Mutex::new(Vec::new()));
        let obj = native_objective(calls.clone());
        let mut opt = optimizer(obj.clone(), 1, history);
        let mut eval = MultiObjectiveEvaluator::cpu(&obj, workers, limit).unwrap();
        let choices = opt.optimise_batched(&mut eval).unwrap();
        check_trace(&opt, &choices);
        let mut evaluated = calls.lock().unwrap().clone();
        evaluated.sort_unstable();
        assert_eq!(evaluated, (0..12).collect::<Vec<_>>());
        assert_eq!(
            eval.counts(),
            BatchCounts {
                requests: 12,
                submitted: 12,
                batches,
                ..Default::default()
            }
        );
    }
}

#[test]
fn two_cpu_workers_overlap_with_an_explicit_limit() {
    use std::sync::Condvar;
    use std::time::Duration;
    let gate = Arc::new((Mutex::new(std::collections::HashSet::new()), Condvar::new()));
    let callbacks = gate.clone();
    let obj = objective()
        .with_evaluator(
            "loss",
            Arc::new(move |g| {
                let (seen, ready) = &*callbacks;
                let mut ids = seen.lock().unwrap();
                ids.insert(std::thread::current().id());
                ready.notify_all();
                let (ids, _) = ready
                    .wait_timeout_while(ids, Duration::from_secs(3), |ids| ids.len() < 2)
                    .unwrap();
                assert_eq!(ids.len(), 2);
                index(&g) as f64
            }),
        )
        .with_evaluator("complexity", Arc::new(|_| 1.));
    let mut opt = optimizer(obj.clone(), 1, false);
    let mut eval = MultiObjectiveEvaluator::cpu(&obj, 2, 6).unwrap();
    opt.optimise_batched(&mut eval).unwrap();
    assert_eq!(gate.0.lock().unwrap().len(), 2);
}

#[test]
fn reject_invalid_limits_and_mismatched_metrics_before_work() {
    let obj = objective();
    assert!(MultiObjectiveEvaluator::cpu(&obj, 0, 3).is_err());
    assert!(MultiObjectiveEvaluator::cpu(&obj, 2, 0).is_err());
    assert!(MultiObjectiveEvaluator::cpu(&Objective::new(HashMap::new()), 1, 2).is_err());
    let other = Objective::multi_objective(
        HashMap::from([
            ("loss".into(), "x".into()),
            ("complexity".into(), "y".into()),
        ]),
        HashMap::new(),
    );
    let mut eval = MultiObjectiveEvaluator::cpu(&obj, 1, 2).unwrap();
    assert!(optimizer(other, 1, true)
        .optimise_batched(&mut eval)
        .is_err());
    assert_eq!(eval.counts(), BatchCounts::default());
}

fn device(batch: MultiObjectiveBatch<'_>) -> Result<Vec<MultiObjectiveResult>, String> {
    assert_eq!(batch.metric_names, ["loss", "complexity"]);
    assert_eq!(batch.quality_count, 1);
    let packed = batch.pack(|node| node.name.parse::<u32>().map_err(|e| e.to_string()))?;
    let values: Vec<[f64; 2]> =
        serde_json::from_value(reference()["evolution"]["values"].clone()).unwrap();
    let scores: Vec<_> = packed
        .nodes
        .iter()
        .rev()
        .flat_map(|&node| values[node as usize])
        .collect();
    let ids = packed.ids.into_iter().rev().collect::<Vec<_>>();
    batch.unpack(&ids, &scores)
}

#[test]
fn device_batches_reconcile_by_id_and_propagate_late_failure() {
    let obj = objective();
    let mut opt = optimizer(obj.clone(), 1, true);
    let mut eval = MultiObjectiveEvaluator::external(&obj, 4, device).unwrap();
    let choices = opt.optimise_batched(&mut eval).unwrap();
    assert_eq!(eval.counts().batches, 4);
    check_trace(&opt, &choices);
    let mut opt = optimizer(obj.clone(), 1, true);
    let mut failing = MultiObjectiveEvaluator::external(&obj, 6, |batch| {
        if batch.requests[0].id >= 6 {
            return Err("device unavailable".to_string());
        }
        device(batch)
    })
    .unwrap();
    assert_eq!(
        opt.optimise_batched(&mut failing).unwrap_err().to_string(),
        "device unavailable"
    );
    assert_eq!(failing.counts().batches, 2);
    assert_eq!(opt.history().unwrap().generations.len(), 1);
}

#[test]
fn packed_dags_keep_shared_parents_parameters_and_local_indices() {
    use irongolem::golem::dag::{ConvertedGraph, ConvertedNode};
    use irongolem::golem::optimisers::EvaluationRequest;
    let node = |i| ConvertedNode {
        name: "op".into(),
        params: [("k".into(), serde_json::json!(i))].into(),
    };
    let mut requests = [
        EvaluationRequest {
            id: 21,
            graph: ConvertedGraph {
                nodes: vec![node(4), node(3), node(2), node(1)],
                edges: vec![(3, 1), (3, 2), (2, 0), (1, 0)],
            },
        },
        EvaluationRequest {
            id: 13,
            graph: ConvertedGraph {
                nodes: vec![node(9)],
                edges: vec![],
            },
        },
    ];
    let names = objective().metric_names();
    let batch = MultiObjectiveBatch {
        requests: &requests,
        metric_names: &names,
        quality_count: 1,
    };
    let packed = batch
        .pack(|node| Ok(node.params["k"].as_u64().unwrap() as u32))
        .unwrap();
    assert_eq!(packed.ids, [21, 13]);
    assert_eq!(packed.nodes, [4, 3, 2, 1, 9]);
    assert_eq!(packed.node_offsets, [0, 4, 5]);
    assert_eq!(packed.edges, [[3, 1], [3, 2], [2, 0], [1, 0]]);
    assert_eq!(packed.edge_offsets, [0, 4, 4]);
    assert!(batch.pack(|_| Err("unsupported".into())).is_err());
    assert!(batch.unpack(&[21, 13], &[2., 3., 1.]).is_err());
    requests[1].graph.edges.push((0, 2));
    let bad = MultiObjectiveBatch {
        requests: &requests,
        metric_names: &names,
        quality_count: 1,
    };
    assert!(bad.pack(|_| Ok(0)).is_err());
}

#[test]
fn five_restarts_share_only_prior_complete_scores() {
    let calls = Arc::new(Mutex::new(Vec::new()));
    let obj = native_objective(calls.clone());
    let scope = ("development", "fit seed 1");
    let mut cache = MultiObjectiveCache::new(scope, &obj).unwrap();
    for restart in 1..=5 {
        let mut opt = optimizer(obj.clone(), 1, true);
        let mut eval = MultiObjectiveEvaluator::cpu(&obj, 2, 4)
            .unwrap()
            .with_cache(&mut cache, &scope, restart)
            .unwrap();
        let choices = opt.optimise_batched(&mut eval).unwrap();
        check_trace(&opt, &choices);
        let warm = restart > 1;
        assert_eq!(
            eval.counts(),
            BatchCounts {
                requests: 12,
                submitted: if warm { 0 } else { 12 },
                batches: if warm { 0 } else { 4 },
                hits: if warm { 12 } else { 0 },
                ..Default::default()
            }
        );
        for choice in choices {
            if warm {
                assert_eq!(choice.metadata["cache_source_restart"], 1);
                assert_eq!(choice.metadata["cache_source_id"], index(&choice.graph));
            } else {
                assert!(!choice.metadata.contains_key("cache_source_id"));
            }
        }
    }
    assert_eq!(calls.lock().unwrap().len(), 12);
}

fn initial(obj: &Objective, labels: &[usize]) -> EvoGraphOptimizer {
    EvoGraphOptimizer::new(
        obj.clone(),
        Some(labels.iter().map(|n| graph(&n.to_string())).collect()),
        GraphRequirements {
            num_of_generations: Some(0),
            keep_n_best: 5,
            ..Default::default()
        },
        GraphGenerationParams::new(vec![]),
        GPAlgorithmParameters::new(labels.len()),
    )
}

#[test]
fn all_failed_cpu_metrics_are_retried_only_in_a_later_search() {
    let attempts = Arc::new(AtomicUsize::new(0));
    let count = attempts.clone();
    let obj = objective()
        .with_fallible_evaluator("loss", move |_| {
            if count.fetch_add(1, Ordering::SeqCst) < 3 {
                Err("temporary failure")
            } else {
                Ok(1.)
            }
        })
        .with_evaluator("complexity", Arc::new(|_| 1.));
    let mut cache = MultiObjectiveCache::new("retry", &obj).unwrap();
    for restart in 1..=3 {
        let mut eval = MultiObjectiveEvaluator::cpu(&obj, 2, 2)
            .unwrap()
            .with_cache(&mut cache, &"retry", restart)
            .unwrap();
        let result = initial(&obj, &[0, 2, 6]).optimise_batched(&mut eval);
        assert_eq!(result.is_err(), restart == 1);
        assert_eq!(eval.counts().failed, if restart == 1 { 3 } else { 0 });
        assert_eq!(eval.counts().hits, if restart == 3 { 3 } else { 0 });
        assert_eq!(
            attempts.load(Ordering::SeqCst),
            if restart == 1 { 3 } else { 6 }
        );
    }
}

#[test]
fn mixed_cache_hits_are_rebound_and_failed_rows_can_be_retried() {
    let obj = objective();
    let mut cache = MultiObjectiveCache::new(1, &obj).unwrap();
    {
        let mut eval = MultiObjectiveEvaluator::external(&obj, 4, |batch| {
            let mut results = device(batch)?;
            results[0].fitness = Err("fit failed".into());
            results[1].fitness = Ok(vec![0., f64::NAN]);
            Ok(results)
        })
        .unwrap()
        .with_cache(&mut cache, &1, 1)
        .unwrap();
        let choices = initial(&obj, &[0, 2, 6, 7])
            .optimise_batched(&mut eval)
            .unwrap();
        assert_eq!(labels(&choices), [0, 2]);
        assert_eq!(eval.counts().failed, 2);
    }
    let mut eval = MultiObjectiveEvaluator::external(&obj, 2, |batch| {
        assert_eq!(
            batch.requests.iter().map(|r| r.id).collect::<Vec<_>>(),
            [0, 2]
        );
        device(batch)
    })
    .unwrap()
    .with_cache(&mut cache, &1, 2)
    .unwrap();
    let mut opt = initial(&obj, &[7, 2, 6, 0]);
    let front = opt.optimise_batched(&mut eval).unwrap();
    assert_eq!(labels(&front), [0, 6, 7, 2]);
    assert_eq!(front[0].metadata["evaluation_id"], 3);
    assert_eq!(front[0].metadata["cache_source_id"], 0);
    assert_eq!(
        eval.counts(),
        BatchCounts {
            requests: 4,
            hits: 2,
            submitted: 2,
            batches: 1,
            ..Default::default()
        }
    );
    assert_eq!(
        labels(&opt.history().unwrap().generations[0].individuals),
        [7, 2, 6, 0]
    );
}

#[test]
fn reject_scope_changes_and_ignore_same_or_future_restarts() {
    let obj = objective();
    let mut cache = MultiObjectiveCache::new(17, &obj).unwrap();
    let other =
        Objective::multi_objective(HashMap::from([("f1".into(), "f1".into())]), HashMap::new());
    assert!(MultiObjectiveEvaluator::external(&other, 2, device)
        .unwrap()
        .with_cache(&mut cache, &17, 1)
        .is_err());
    assert!(MultiObjectiveEvaluator::external(&obj, 2, device)
        .unwrap()
        .with_cache(&mut cache, &18, 1)
        .is_err());
    for restart in [2, 2, 1, 3] {
        let mut eval = MultiObjectiveEvaluator::external(&obj, 2, device)
            .unwrap()
            .with_cache(&mut cache, &17, restart)
            .unwrap();
        let mut opt = initial(&obj, &[0, 0, 2]);
        let result = opt.optimise_batched(&mut eval).unwrap();
        assert_eq!(eval.counts().hits, if restart > 2 { 3 } else { 0 });
        if restart == 3 {
            assert_eq!(result[0].metadata["cache_source_restart"], 2);
            assert_eq!(result[0].metadata["cache_source_id"], 0);
        }
    }
}

#[test]
fn malformed_second_chunk_publishes_no_partial_successes() {
    let obj = objective();
    for fault in 0..5 {
        let mut cache = MultiObjectiveCache::new(1, &obj).unwrap();
        {
            let mut eval = MultiObjectiveEvaluator::external(&obj, 2, |batch| {
                let later = batch.requests[0].id > 0;
                let mut rows = device(batch)?;
                if later {
                    match fault {
                        0 => {
                            rows.pop();
                        }
                        1 => rows[0].id = rows[1].id,
                        2 => rows[0].id = 0,
                        3 => rows[0].fitness = Ok(vec![1.]),
                        _ => return Err("interrupted".to_string()),
                    }
                }
                Ok(rows)
            })
            .unwrap()
            .with_cache(&mut cache, &1, 1)
            .unwrap();
            let mut opt = initial(&obj, &[0, 2, 6, 7]);
            assert!(opt.optimise_batched(&mut eval).is_err());
            assert_eq!(eval.counts().batches, 2);
            assert!(opt.history().unwrap().generations.is_empty());
        }
        let mut eval = MultiObjectiveEvaluator::external(&obj, 4, device)
            .unwrap()
            .with_cache(&mut cache, &1, 2)
            .unwrap();
        initial(&obj, &[0, 2, 6, 7])
            .optimise_batched(&mut eval)
            .unwrap();
        assert_eq!(eval.counts().submitted, 4);
    }
}

#[test]
fn generational_and_facade_paths_match_the_014_choices() {
    let obj = objective();
    let mut eval = MultiObjectiveEvaluator::external(&obj, 5, device).unwrap();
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
    let choices = opt.optimise_batched(&mut eval).unwrap();
    assert_eq!(
        labels(&opt.history().unwrap().generations[1].individuals),
        [6, 7, 8, 9, 10, 11]
    );
    assert_eq!(
        serde_json::json!(labels(&choices)),
        reference()["evolution"]["front"]
    );
    assert!(opt.optimise_batched(&mut eval).is_err());
    assert_eq!(eval.counts().submitted, 12);

    let mut facade = Golem::new(
        None,
        Some(5),
        1,
        Some((0..6).map(|i| (*graph(&i.to_string())).clone()).collect()),
        obj.clone(),
        Some(6),
        vec![MutationTypesEnum::SingleChange],
        vec![CrossoverTypesEnum::None],
        (6..12).map(|i| i.to_string()).collect(),
    )
    .unwrap();
    facade.gp_algorithm_parameters = options();
    facade.graph_requirements.num_of_generations = Some(1);
    facade.graph_requirements.keep_n_best = 2;
    assert_eq!(
        labels(&facade.optimise_batched(&mut eval).unwrap()),
        labels(&choices)
    );
    assert_eq!(eval.counts().submitted, 24);
}

#[test]
fn extension_skips_valid_parents_and_preserves_history_order() {
    let obj = native_objective(Arc::default());
    let build = || {
        EvoGraphOptimizer::new(
            obj.clone(),
            Some(vec![graph("0")]),
            GraphRequirements {
                num_of_generations: Some(0),
                ..Default::default()
            },
            GraphGenerationParams::new((1..6).map(|i| i.to_string()).collect()),
            options(),
        )
    };
    let mut plain = build();
    let reference = plain
        .optimise_individuals(&ObjectiveEvaluate::new(obj.clone()))
        .unwrap();
    let mut batched = build();
    let mut eval = MultiObjectiveEvaluator::cpu(&obj, 2, 2).unwrap();
    let result = batched.optimise_batched(&mut eval).unwrap();
    assert_eq!(labels(&result), labels(&reference));
    assert_eq!(
        labels(&batched.history().unwrap().generations[1].individuals),
        labels(&plain.history().unwrap().generations[1].individuals)
    );
    assert_eq!(
        eval.counts(),
        BatchCounts {
            requests: 6,
            submitted: 6,
            batches: 4,
            inherited: 1,
            ..Default::default()
        }
    );
    let mut queued = build();
    let mut q = Queue::default();
    let mut asynchronous = MultiObjectiveEvaluator::asynchronous(&obj, 2, &mut q).unwrap();
    let result = queued.optimise_batched(&mut asynchronous).unwrap();
    assert_eq!(labels(&result), labels(&reference));
    assert_eq!(asynchronous.counts(), eval.counts());
    assert_eq!(
        labels(&queued.history().unwrap().generations[1].individuals),
        labels(&plain.history().unwrap().generations[1].individuals)
    );
}

#[test]
fn expired_budget_skips_dispatch_even_on_a_warm_restart() {
    let obj = objective();
    let mut cache = MultiObjectiveCache::new(1, &obj).unwrap();
    for restart in [1, 2] {
        let mut eval = MultiObjectiveEvaluator::external(&obj, 3, device)
            .unwrap()
            .with_cache(&mut cache, &1, restart)
            .unwrap();
        let mut opt = initial(&obj, &[0, 2, 6]);
        if restart == 1 {
            opt.optimise_batched(&mut eval).unwrap();
        } else {
            opt.populational.timer =
                irongolem::golem::optimisers::OptimisationTimer::new(std::time::Duration::ZERO);
            assert!(opt.optimise_batched(&mut eval).is_err());
            assert_eq!(eval.counts(), BatchCounts::default());
        }
    }
}

#[test]
fn cache_separates_parameters_and_edge_direction_and_ignores_fresh_uids() {
    use irongolem::golem::dag::{ConvertedGraph, ConvertedNode};
    let obj = objective()
        .with_evaluator("loss", Arc::new(|_| 0.))
        .with_evaluator("complexity", Arc::new(|_| 2.));
    let pair = |v, edge| ConvertedGraph {
        nodes: vec![
            ConvertedNode {
                name: "a".into(),
                params: [("v".into(), serde_json::json!(v))].into(),
            },
            ConvertedNode {
                name: "b".into(),
                params: Default::default(),
            },
        ],
        edges: vec![edge],
    };
    let mut cache = MultiObjectiveCache::new(1, &obj).unwrap();
    for (i, graph) in [
        pair(1, (0, 1)),
        pair(2, (0, 1)),
        pair(1, (1, 0)),
        pair(1, (0, 1)),
    ]
    .into_iter()
    .enumerate()
    {
        let mut opt = EvoGraphOptimizer::new(
            obj.clone(),
            Some(vec![Arc::new(graph.to_dag().unwrap())]),
            GraphRequirements {
                num_of_generations: Some(0),
                ..Default::default()
            },
            GraphGenerationParams::new(vec![]),
            GPAlgorithmParameters::new(1),
        );
        let mut eval = MultiObjectiveEvaluator::cpu(&obj, 1, 1)
            .unwrap()
            .with_cache(&mut cache, &1, i as u64)
            .unwrap();
        opt.optimise_batched(&mut eval).unwrap();
        assert_eq!(eval.counts().hits, usize::from(i == 3));
    }
}

#[test]
fn scalar_error_results_remain_usable_without_type_annotations() {
    use irongolem::golem::optimisers::EvaluationResult;
    let failed = EvaluationResult {
        id: 8,
        fitness: Err("failed".into()),
    };
    assert!(failed.fitness.is_err());
}

#[test]
fn large_population_respects_request_and_cache_limits() {
    use irongolem::golem::adapter::OptimizationAdapter;
    struct CountRestores(Arc<AtomicUsize>);
    impl OptimizationAdapter for CountRestores {
        fn adapt_graph(&self, graph: GraphDelegate) -> Arc<GraphDelegate> {
            Arc::new(graph)
        }
        fn restore_graph(&self, graph: Arc<GraphDelegate>) -> GraphDelegate {
            self.0.fetch_add(1, Ordering::Relaxed);
            (*graph).clone()
        }
    }
    let obj = objective();
    let mut cache = MultiObjectiveCache::bounded(42, &obj, 73).unwrap();
    let input = (0..4097).collect::<Vec<_>>();
    for restart in 1..=2 {
        let restored = Arc::new(AtomicUsize::new(0));
        let mut opt = initial(&obj, &input);
        opt.populational.base.graph_generation_params.adapter =
            Arc::new(CountRestores(restored.clone()));
        let mut eval = MultiObjectiveEvaluator::external(&obj, 31, |b| {
            assert!(b.requests.len() <= 31);
            assert_eq!(
                restored.load(Ordering::Relaxed),
                b.requests.last().unwrap().id + 1
            );
            Ok(b.requests
                .iter()
                .rev()
                .map(|r| MultiObjectiveResult {
                    id: r.id,
                    fitness: Ok(vec![r.id as f64, 1.]),
                })
                .collect())
        })
        .unwrap()
        .with_cache(&mut cache, &42, restart)
        .unwrap();
        let best = opt.optimise_batched(&mut eval).unwrap();
        assert_eq!(labels(&best), [0]);
        assert_eq!(eval.counts().hits, if restart == 1 { 0 } else { 73 });
        assert_eq!(eval.counts().submitted + eval.counts().hits, input.len());
        drop(eval);
        assert_eq!(cache.len(), 73);
        let rows = &opt.history().unwrap().generations[0].individuals;
        assert_eq!(labels(rows), input);
        assert!(rows
            .iter()
            .enumerate()
            .all(|(i, r)| r.fitness.values() == [i as f64, 1.]));
    }
}

#[test]
fn bounded_cache_skips_failed_and_duplicate_keys_before_reaching_capacity() {
    let obj = objective();
    let mut cache = MultiObjectiveCache::bounded(1, &obj, 2).unwrap();
    {
        let mut eval = MultiObjectiveEvaluator::external(&obj, 1, |b| {
            let mut rows = device(b)?;
            if rows[0].id == 0 {
                rows[0].fitness = Err("first failed".into());
            }
            Ok(rows)
        })
        .unwrap()
        .with_cache(&mut cache, &1, 1)
        .unwrap();
        initial(&obj, &[0, 0, 0, 2, 6])
            .optimise_batched(&mut eval)
            .unwrap();
    }
    let mut eval = MultiObjectiveEvaluator::external(&obj, 4, device)
        .unwrap()
        .with_cache(&mut cache, &1, 2)
        .unwrap();
    let mut opt = initial(&obj, &[6, 0, 2]);
    opt.optimise_batched(&mut eval).unwrap();
    assert_eq!(eval.counts().hits, 2);
    let rows = &opt.history().unwrap().generations[0].individuals;
    assert!(!rows[0].metadata.contains_key("cache_source_id"));
    assert_eq!(rows[1].metadata["cache_source_id"], 1);
    assert_eq!(rows[2].metadata["cache_source_id"], 3);
}

#[derive(Default)]
struct Queue {
    pending: std::collections::VecDeque<Vec<MultiObjectiveResult>>,
    events: Vec<String>,
    fault: Option<&'static str>,
}

impl irongolem::golem::optimisers::AsyncBatchEvaluator for Queue {
    fn pending(&self) -> usize {
        self.pending.len()
    }
    fn submit(&mut self, b: MultiObjectiveBatch<'_>) -> Result<(), String> {
        assert!(self.pending.len() < 2);
        let id = b.requests[0].id;
        self.events.push(format!("+{id}"));
        if self.fault == Some("submit") && id == 2 {
            return Err("submit".into());
        }
        self.pending.push_back(device(b)?);
        Ok(())
    }
    fn collect(&mut self) -> Result<Vec<MultiObjectiveResult>, String> {
        let mut rows = self.pending.pop_front().unwrap();
        let id = rows.last().unwrap().id;
        self.events.push(format!("-{id}"));
        if id == 2 {
            match self.fault {
                Some("collect") => return Err("collect".into()),
                Some("id") => rows[0].id = 0,
                Some("width") => rows[0].fitness = Ok(vec![0.]),
                Some("row") => rows[0].fitness = Err("bad graph".into()),
                _ => {}
            }
        }
        Ok(rows)
    }
}

#[test]
fn asynchronous_populations_overlap_and_drain_before_selection() {
    let obj = objective();
    let mut q = Queue::default();
    let mut cache = MultiObjectiveCache::new(1, &obj).unwrap();
    for restart in 1..=2 {
        let mut opt = optimizer(obj.clone(), 1, true);
        let mut eval = MultiObjectiveEvaluator::asynchronous(&obj, 2, &mut q)
            .unwrap()
            .with_cache(&mut cache, &1, restart)
            .unwrap();
        let choices = opt.optimise_batched(&mut eval).unwrap();
        check_trace(&opt, &choices);
        assert_eq!(eval.counts().hits, if restart == 1 { 0 } else { 12 });
        assert_eq!(eval.counts().submitted, if restart == 1 { 12 } else { 0 });
    }
    assert_eq!(
        q.events,
        ["+0", "+2", "-0", "+4", "-2", "-4", "+6", "+8", "-6", "+10", "-8", "-10"]
    );
    assert!(q.pending.is_empty());
}

#[test]
fn asynchronous_failures_drain_and_rollback_the_population() {
    let obj = objective();
    for fault in ["submit", "collect", "id", "width"] {
        let mut q = Queue {
            fault: Some(fault),
            ..Queue::default()
        };
        let mut cache = MultiObjectiveCache::bounded(1, &obj, 3).unwrap();
        let mut opt = initial(&obj, &[0, 1, 2, 3, 4, 5]);
        let mut eval = MultiObjectiveEvaluator::asynchronous(&obj, 2, &mut q)
            .unwrap()
            .with_cache(&mut cache, &1, 1)
            .unwrap();
        assert!(opt.optimise_batched(&mut eval).is_err());
        drop(eval);
        assert!(q.pending.is_empty());
        assert!(cache.is_empty());
        assert!(opt.history().unwrap().generations.is_empty());
    }
}

#[test]
fn asynchronous_tail_and_mixed_hits_preserve_first_success() {
    let obj = objective();
    let mut q = Queue {
        fault: Some("row"),
        ..Queue::default()
    };
    let mut cache = MultiObjectiveCache::bounded(1, &obj, 3).unwrap();
    for restart in 1..=2 {
        let mut opt = initial(&obj, &[0, 1, 2, 3, 4]);
        let mut eval = MultiObjectiveEvaluator::asynchronous(&obj, 2, &mut q)
            .unwrap()
            .with_cache(&mut cache, &1, restart)
            .unwrap();
        opt.optimise_batched(&mut eval).unwrap();
        let rows = &opt.history().unwrap().generations[0].individuals;
        if restart == 1 {
            assert_eq!(labels(rows), [0, 1, 2, 4]);
            assert_eq!(eval.counts().failed, 1);
        } else {
            assert_eq!(labels(rows), [0, 1, 2, 3, 4]);
            assert_eq!(eval.counts().hits, 3);
            assert_eq!(rows[2].metadata["cache_source_id"], 2);
        }
    }
    assert_eq!(q.events, ["+0", "+2", "-0", "+4", "-2", "-4", "+3", "-3"]);
}

#[test]
fn asynchronous_queue_must_be_idle_and_respect_the_deadline() {
    let obj = objective();
    let mut q = Queue::default();
    q.pending.push_back(Vec::new());
    assert!(MultiObjectiveEvaluator::asynchronous(&obj, 2, &mut q).is_err());
    assert_eq!(q.pending.len(), 1);
    q.pending.clear();
    assert!(MultiObjectiveEvaluator::asynchronous(&obj, 0, &mut q).is_err());
    let mut opt = initial(&obj, &[0, 1, 2]);
    opt.populational.timer =
        irongolem::golem::optimisers::OptimisationTimer::new(std::time::Duration::ZERO);
    let mut eval = MultiObjectiveEvaluator::asynchronous(&obj, 2, &mut q).unwrap();
    assert!(opt.optimise_batched(&mut eval).is_err());
    assert_eq!(eval.counts(), BatchCounts::default());
    drop(eval);
    assert!(q.events.is_empty());
}
