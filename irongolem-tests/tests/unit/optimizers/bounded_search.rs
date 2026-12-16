use std::collections::BTreeMap;
use std::sync::Arc;

use irongolem::golem::dag::{
    ConvertedGraph, ConvertedNode, Graph, GraphDelegate, LinkedGraphNode, ReconnectType,
};
use irongolem::golem::optimisers::genetic::{
    evaluate_sequential, optimise_bounded, optimise_bounded_distinct, optimise_bounded_with,
    optimise_bounded_with_mutation, EvaluationCounts, EvaluationResult, GraphSource, IndexedGraph,
    MutationProposal, OptNodeFactory, RunReport, SearchConfig, StopReason,
};
use serde_json::Value;

fn fixture() -> Value {
    serde_json::from_str(include_str!(
        "../../../../benchmarks/001-core-graph-search/data/core_graph_search.json"
    ))
    .unwrap()
}

#[test]
fn distinct_search_spends_a_full_budget_and_replays() {
    let graphs: Vec<_> = (0..60).map(|id| graph_named(id)).collect();
    let destinations: Vec<_> = (0..60).collect();
    let space: Vec<_> = graphs
        .iter()
        .map(|graph| IndexedGraph {
            graph,
            edits: vec![
                ("branch", destinations.clone()),
                ("replacement", destinations.clone()),
            ],
        })
        .collect();
    let run = || {
        let mut submitted = std::collections::BTreeSet::new();
        let mut fits = 0;
        let report = optimise_bounded_distinct(
            &space,
            &[0, 1, 2, 3, 4, 5],
            &config(9, 60),
            |_| true,
            |batch| {
                assert_eq!(batch.len(), 6);
                Ok(evaluate_sequential(batch, |graph| {
                    assert!(submitted.insert(graph.nodes[0].name.clone()));
                    fits += 5;
                    Ok(graph.nodes[0].name.parse::<f64>().unwrap())
                }))
            },
        )
        .unwrap();
        assert_eq!(fits, 300);
        assert_eq!(report.evolution_steps, 9);
        assert_eq!(report.stop_reason, StopReason::EvaluationLimit);
        assert!(report.filtered_edits.last().copied().unwrap() > 0);
        report
    };
    assert_eq!(run(), run());
}

#[test]
fn distinct_search_uses_earlier_scored_parents_and_preserves_failed_reservations() {
    let graphs: Vec<_> = (0..6).map(|id| graph_named(id)).collect();
    let space: Vec<_> = [
        vec![("replacement", vec![2, 3])],
        vec![("replacement", vec![4])],
        vec![],
        vec![],
        vec![("branch", vec![4, 5])],
        vec![],
    ]
    .into_iter()
    .zip(&graphs)
    .map(|(edits, graph)| IndexedGraph { graph, edits })
    .collect();
    let report = optimise_bounded_distinct(
        &space,
        &[0, 1],
        &config(9, 10),
        |_| true,
        |batch| {
            Ok(evaluate_sequential(batch, |graph| {
                match graph.nodes[0].name.as_str() {
                    "0" => Ok(0.0),
                    "1" => Ok(1.0),
                    "4" => Err("fixture failure".into()),
                    "5" => panic!("a failed individual cannot be a parent"),
                    _ => Ok(-1.0),
                }
            }))
        },
    )
    .unwrap();
    let earlier_parent = report
        .evaluations
        .iter()
        .find(|row| row.graph == graphs[4])
        .unwrap();
    assert_eq!(earlier_parent.parent_id, Some(1));
    assert_eq!(
        report
            .evaluations
            .iter()
            .filter(|row| row.graph == graphs[4])
            .count(),
        1
    );
    assert_eq!(report.counts.attempted, 5);
    assert_eq!(report.counts.failed, 1);
    assert_eq!(report.stop_reason, StopReason::NoValidOffspring);
    assert!(report.filtered_edits.last().copied().unwrap() > 0);
}

fn graph_named(id: usize) -> ConvertedGraph {
    ConvertedGraph {
        nodes: vec![ConvertedNode {
            name: id.to_string(),
            params: BTreeMap::new(),
        }],
        edges: Vec::new(),
    }
}

#[test]
fn structural_mutation_preserves_lineage_and_truncates_the_final_batch() {
    let fixture = fixture();
    let chain = starting_graph(&fixture, "chain");
    let branch = starting_graph(&fixture, "shared-parent");
    let starting: Vec<_> = (0..6)
        .map(|id| {
            let mut graph = chain.clone();
            graph.nodes[0].name = format!("starter-{id}");
            graph
        })
        .collect();
    let config = SearchConfig {
        seed: 1,
        max_generations: 9,
        max_evaluations: 7,
        operations: Vec::new(),
    };
    let mut batch_sizes = Vec::new();
    let mut nominated_parent = None;
    let report = optimise_bounded_with_mutation(
        &starting,
        &config,
        |_| true,
        |parent, _| {
            assert!(starting.contains(parent));
            nominated_parent = Some(parent.clone());
            Ok(Some(MutationProposal {
                graph: branch.clone(),
                edit: Some("branch".into()),
            }))
        },
        |batch| {
            batch_sizes.push(batch.len());
            Ok(evaluate_sequential(batch, |graph| {
                Ok(if graph == &branch { 0.0 } else { 1.0 })
            }))
        },
    );
    assert_eq!(batch_sizes, [6, 1]);
    assert_eq!(report.counts.attempted, 7);
    assert_eq!(report.evolution_steps, 1);
    assert_eq!(report.stop_reason, StopReason::EvaluationLimit);
    assert!(report.evaluations[..6].iter().all(|row| row.edit.is_none()));
    let winner = report.best().unwrap();
    assert_eq!(winner.id, 6);
    let parent_id = winner.parent_id.unwrap();
    assert!(parent_id < starting.len());
    assert_eq!(
        nominated_parent.as_ref(),
        Some(&report.evaluations[parent_id].graph)
    );
    assert_eq!(winner.edit.as_deref(), Some("branch"));
    assert_eq!(winner.graph, branch);
}

fn starting_graph(fixture: &Value, label: &str) -> ConvertedGraph {
    let graph = fixture["starting_graphs"]
        .as_array()
        .unwrap()
        .iter()
        .find(|graph| graph["label"] == label)
        .unwrap();
    serde_json::from_value(graph.clone()).unwrap()
}

#[test]
fn graph_round_trip_preserves_parameters_edges_and_shared_parents() {
    let fixture = fixture();
    for case in fixture["starting_graphs"].as_array().unwrap() {
        let expected: ConvertedGraph = serde_json::from_value(case.clone()).unwrap();
        let graph = expected.to_dag().unwrap();
        assert_eq!(ConvertedGraph::from_graph(&graph).unwrap(), expected);
    }

    let graph = starting_graph(&fixture, "shared-parent").to_dag().unwrap();
    let nodes = graph.nodes();
    assert!(Arc::ptr_eq(
        &nodes[1].read().unwrap().nodes_from[0],
        &nodes[0]
    ));
    assert!(Arc::ptr_eq(
        &nodes[2].read().unwrap().nodes_from[0],
        &nodes[0]
    ));
    assert_eq!(
        starting_graph(&fixture, "two-roots")
            .to_dag()
            .unwrap()
            .root_nodes()
            .len(),
        2
    );
}

#[test]
fn checked_import_rejects_malformed_or_invalid_dags() {
    let fixture = fixture();
    let graph = starting_graph(&fixture, "chain");
    for edges in [
        vec![(3, 0)],
        vec![(0, 3)],
        vec![(0, 0), (0, 1), (1, 2)],
        vec![(0, 1), (1, 0), (1, 2)],
        vec![(0, 1), (0, 1), (1, 2)],
        vec![(0, 1)],
    ] {
        let invalid = ConvertedGraph {
            nodes: graph.nodes.clone(),
            edges,
        };
        assert!(invalid.to_dag().is_err(), "{invalid:?}");
    }
    let empty = ConvertedGraph {
        nodes: Vec::new(),
        edges: Vec::new(),
    };
    assert!(empty.to_dag().is_err());
}

#[test]
fn checked_export_rejects_a_parent_outside_the_graph() {
    let node = LinkedGraphNode::from_name("B");
    let graph = GraphDelegate::new(node.clone());
    node.write()
        .unwrap()
        .nodes_from
        .push(LinkedGraphNode::from_name("A"));
    assert!(ConvertedGraph::from_graph(&graph).is_err());
}

#[test]
fn delete_with_single_reconnects_only_the_single_child_case() {
    let fixture = fixture();
    for edit in fixture["edits"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|edit| edit["operation"] == "delete_node")
    {
        let input = starting_graph(&fixture, edit["input"].as_str().unwrap());
        let mut graph = input.to_dag().unwrap();
        let untouched = input.to_dag().unwrap();
        let index = edit["node"].as_u64().unwrap() as usize;
        graph.delete_node(&graph.nodes()[index], ReconnectType::Single);

        let expected: ConvertedGraph = serde_json::from_value(edit["expected"].clone()).unwrap();
        let actual = ConvertedGraph::from_graph(&graph).unwrap();
        assert_eq!(actual, expected, "{}", edit["label"]);
        assert_eq!(
            actual.to_dag().is_ok(),
            edit["expected"]["valid"].as_bool().unwrap()
        );
        assert_eq!(ConvertedGraph::from_graph(&untouched).unwrap(), input);
    }
}

fn config(max_generations: usize, max_evaluations: usize) -> SearchConfig {
    SearchConfig {
        seed: 1,
        max_generations,
        max_evaluations,
        operations: vec!["A".into(), "B".into()],
    }
}

fn score(graph: &ConvertedGraph) -> f64 {
    graph.nodes.iter().filter(|node| node.name != "A").count() as f64
}

fn run_reference(initial: &[ConvertedGraph], config: &SearchConfig) -> RunReport {
    optimise_bounded(
        initial,
        config,
        |_| true,
        |batch| evaluate_sequential(batch, |graph| Ok(score(graph))),
    )
}

#[test]
fn two_generations_find_the_known_winner_without_mutating_the_input() {
    let fixture = fixture();
    let initial = [starting_graph(&fixture, "single-node")];
    let report = run_reference(&initial, &config(2, 5));

    assert_eq!(report.stop_reason, StopReason::GenerationLimit);
    assert_eq!(report.evolution_steps, 2);
    assert_eq!(report.generations, [vec![0], vec![1], vec![1]]);
    assert_eq!(
        report.counts,
        EvaluationCounts {
            attempted: 3,
            successful: 3,
            failed: 0,
            reused: 1,
        }
    );
    let best = report.best().unwrap();
    assert_eq!(best.fitness, Ok(0.0));
    assert_eq!(best.parent_id, Some(0));
    assert_eq!(best.graph.nodes[0].name, "A");
    assert_eq!(report.evaluations[2].parent_id, Some(best.id));
    assert_eq!(report.evaluations[2].fitness, Ok(1.0));
    assert_eq!(initial[0], starting_graph(&fixture, "single-node"));
}

#[test]
fn seeded_runs_reproduce_the_full_history_with_multiple_parents() {
    let fixture = fixture();
    let initial: Vec<ConvertedGraph> = fixture["starting_graphs"]
        .as_array()
        .unwrap()
        .iter()
        .map(|case| serde_json::from_value(case.clone()).unwrap())
        .collect();
    let expected_input = initial.clone();

    let first = run_reference(&initial, &config(2, 30));
    let second = run_reference(&initial, &config(2, 30));

    assert_eq!(first, second);
    assert_eq!(first.evolution_steps, 2);
    assert_eq!(first.counts.attempted, 15);
    assert!(first.best().unwrap().fitness.as_ref().unwrap() <= &1.0);
    assert_eq!(initial, expected_input);
}

#[test]
fn evaluation_limit_truncates_a_batch_and_takes_priority() {
    let fixture = fixture();
    let graph = starting_graph(&fixture, "single-node");
    let initial = [graph.clone(), graph.clone(), graph];
    let mut batch_sizes = Vec::new();
    let report = optimise_bounded(
        &initial,
        &config(1, 4),
        |_| true,
        |batch| {
            batch_sizes.push(batch.len());
            evaluate_sequential(batch, |graph| Ok(score(graph)))
        },
    );

    assert_eq!(batch_sizes, [3, 1]);
    assert_eq!(report.counts.attempted, 4);
    assert_eq!(report.stop_reason, StopReason::EvaluationLimit);
    assert_eq!(report.evolution_steps, 1);
    assert_eq!(report.best().unwrap().fitness, Ok(0.0));
}

#[test]
fn zero_limits_allow_no_attempts_or_initial_evaluation_only() {
    let initial = [starting_graph(&fixture(), "single-node")];
    let no_attempts = optimise_bounded(
        &initial,
        &config(0, 0),
        |_| true,
        |_| panic!("The evaluator must not run with a zero attempt budget"),
    );
    assert_eq!(no_attempts.stop_reason, StopReason::EvaluationLimit);
    assert_eq!(no_attempts.counts, EvaluationCounts::default());
    assert!(no_attempts.best().is_none());

    let initial_only = run_reference(&initial, &config(0, 3));
    assert_eq!(initial_only.stop_reason, StopReason::GenerationLimit);
    assert_eq!(initial_only.evolution_steps, 0);
    assert_eq!(initial_only.counts.attempted, 1);
    assert_eq!(initial_only.best().unwrap().fitness, Ok(1.0));
}

#[test]
fn reconciles_reordered_results_and_rejects_bad_scores() {
    let initial = vec![starting_graph(&fixture(), "single-node"); 8];
    let report = optimise_bounded(
        &initial,
        &config(0, 8),
        |_| true,
        |_| {
            [
                (6, Ok(-0.0)),
                (1, Err("scorer failed".into())),
                (2, Ok(-500.0)),
                (2, Ok(-600.0)),
                (2, Ok(-700.0)),
                (4, Ok(f64::NAN)),
                (5, Ok(f64::INFINITY)),
                (7, Ok(f64::NEG_INFINITY)),
                (0, Ok(0.0)),
                (usize::MAX, Ok(-999.0)),
            ]
            .into_iter()
            .map(|(id, fitness)| EvaluationResult { id, fitness })
            .collect()
        },
    );

    assert_eq!(
        report.counts,
        EvaluationCounts {
            attempted: 8,
            successful: 2,
            failed: 6,
            reused: 0,
        }
    );
    assert_eq!(report.generations, [vec![0, 6]]);
    assert_eq!(report.best().unwrap().id, 0);
    assert!(report.evaluations[6]
        .fitness
        .as_ref()
        .unwrap()
        .is_sign_negative());
    assert_eq!(report.unknown_result_ids, [usize::MAX]);
    assert_eq!(
        report.evaluations[1].fitness.as_ref().unwrap_err(),
        "scorer failed"
    );
    for (id, reason) in [
        (2, "duplicate"),
        (3, "missing"),
        (4, "finite"),
        (5, "finite"),
        (7, "finite"),
    ] {
        assert!(report.evaluations[id]
            .fitness
            .as_ref()
            .unwrap_err()
            .contains(reason));
    }
}

#[test]
fn invalid_input_and_caller_rules_are_applied_before_evaluation() {
    struct DomainGraph {
        operations: Vec<(String, BTreeMap<String, Value>)>,
        dependencies: Vec<(usize, usize)>,
    }

    let fixture = fixture();
    let allowed = starting_graph(&fixture, "shared-parent");
    let mut malformed = allowed.clone();
    malformed.edges.push((99, 0));
    let rejected = starting_graph(&fixture, "two-roots");
    let mut seen = Vec::new();
    let report = optimise_bounded(
        &[malformed, allowed.clone(), rejected],
        &config(0, 3),
        |graph| graph.edges.contains(&(2, 3)),
        |batch| {
            evaluate_sequential(batch, |graph| {
                let pipeline = DomainGraph {
                    operations: graph
                        .nodes
                        .iter()
                        .map(|node| (node.name.clone(), node.params.clone()))
                        .collect(),
                    dependencies: graph.edges.clone(),
                };
                let restored = ConvertedGraph {
                    nodes: pipeline
                        .operations
                        .into_iter()
                        .map(|(name, params)| ConvertedNode { name, params })
                        .collect(),
                    edges: pipeline.dependencies,
                };
                seen.push(restored.clone());
                Ok(score(&restored))
            })
        },
    );

    assert_eq!(seen, [allowed]);
    assert_eq!(report.counts.attempted, 1);
    assert_eq!(report.counts.successful, 1);
    assert_eq!(report.counts.failed, 0);
    assert_eq!(report.rejected_graphs.len(), 2);
    assert_eq!(report.rejected_graphs[0].source, GraphSource::Initial(0));
    assert_eq!(report.rejected_graphs[1].source, GraphSource::Initial(2));
}

#[test]
fn rejected_initial_graphs_never_reach_the_evaluator() {
    let initial = [starting_graph(&fixture(), "single-node")];
    let report = optimise_bounded(
        &initial,
        &config(3, 10),
        |_| false,
        |_| panic!("The evaluator must not run without an admissible graph"),
    );

    assert_eq!(report.stop_reason, StopReason::NoValidInitialGraph);
    assert_eq!(report.counts, EvaluationCounts::default());
    assert!(report.best().is_none());
    assert_eq!(report.rejected_graphs.len(), 1);
}

#[test]
fn all_failed_initial_evaluations_leave_no_scored_parents() {
    let initial = [starting_graph(&fixture(), "single-node")];
    for (limit, expected_stop) in [
        (10, StopReason::NoScoredParents),
        (1, StopReason::EvaluationLimit),
    ] {
        let report = optimise_bounded(
            &initial,
            &config(3, limit),
            |_| true,
            |batch| evaluate_sequential(batch, |_| Err("scorer failed".into())),
        );

        assert_eq!(report.stop_reason, expected_stop);
        assert!(report.best().is_none());
        assert_eq!(report.evolution_steps, 0);
        assert_eq!(report.counts.attempted, 1);
        assert_eq!(report.counts.failed, 1);
    }
}

#[test]
fn failed_offspring_can_leave_scored_parents_for_a_later_step() {
    let initial = [starting_graph(&fixture(), "single-node")];
    let report = optimise_bounded(
        &initial,
        &config(2, 5),
        |_| true,
        |batch| {
            batch
                .iter()
                .map(|request| EvaluationResult {
                    id: request.id,
                    fitness: if request.id == 1 {
                        Err("temporary failure".into())
                    } else {
                        Ok(score(&request.graph))
                    },
                })
                .collect()
        },
    );

    assert_eq!(report.generations, [vec![0], vec![0], vec![2]]);
    assert_eq!(report.counts.attempted, 3);
    assert_eq!(report.counts.successful, 2);
    assert_eq!(report.counts.failed, 1);
    assert_eq!(report.counts.reused, 1);
    assert_eq!(report.best().unwrap().fitness, Ok(0.0));
}

#[test]
fn rejects_offspring_before_dispatch_and_stops_without_a_new_generation() {
    let initial = [starting_graph(&fixture(), "single-node")];
    let report = optimise_bounded(
        &initial,
        &config(2, 5),
        |graph| graph.nodes[0].name == "B",
        |batch| evaluate_sequential(batch, |graph| Ok(score(graph))),
    );

    assert_eq!(report.stop_reason, StopReason::NoValidOffspring);
    assert_eq!(report.evolution_steps, 1);
    assert_eq!(report.generations, [vec![0]]);
    assert_eq!(report.best().unwrap().fitness, Ok(1.0));
    assert_eq!(report.counts.attempted, 1);
    assert_eq!(report.counts.failed, 0);
    assert_eq!(report.rejected_graphs.len(), 1);
    assert_eq!(report.rejected_graphs[0].source, GraphSource::Offspring(0));
}

#[test]
fn an_interrupted_batch_charges_each_attempt_and_preserves_earlier_results() {
    let initial = [starting_graph(&fixture(), "single-node")];
    let config = config(5, 12);
    let factory = OptNodeFactory::new(config.operations.clone());
    let mut submissions = Vec::new();
    let report = optimise_bounded_with(
        &initial,
        &config,
        &factory,
        |_| true,
        |batch| {
            let id = batch[0].id;
            submissions.push(id);
            if id == 0 {
                Ok(evaluate_sequential(batch, |_| Ok(1.0)))
            } else {
                Err("evaluator closed the pipe".into())
            }
        },
    );
    assert_eq!(submissions, [0, 1]);
    assert_eq!(report.stop_reason, StopReason::EvaluatorInterrupted);
    assert_eq!(
        report.interruption.as_deref(),
        Some("evaluator closed the pipe")
    );
    assert_eq!(report.evolution_steps, 1);
    assert_eq!(report.counts.attempted, 2);
    assert_eq!(report.counts.successful, 1);
    assert_eq!(report.counts.failed, 1);
    assert_eq!(
        report.evaluations[1].fitness.as_ref().unwrap_err(),
        "evaluator closed the pipe"
    );
    assert_eq!(report.best().unwrap().id, 0);
}

#[test]
fn operation_groups_preserve_pipeline_roles_and_produce_novel_offspring() {
    fn pipeline(preprocessor: &str, classifier: &str) -> ConvertedGraph {
        ConvertedGraph {
            nodes: [preprocessor, classifier]
                .into_iter()
                .map(|name| ConvertedNode {
                    name: name.into(),
                    params: BTreeMap::new(),
                })
                .collect(),
            edges: vec![(0, 1)],
        }
    }
    let initial = [
        pipeline("scaling", "logit"),
        pipeline("normalization", "knn"),
    ];
    let factory = OptNodeFactory::from_operation_groups(vec![
        vec!["scaling".into(), "normalization".into()],
        vec!["logit".into(), "knn".into()],
    ]);
    let config = config(5, 12);
    let report = optimise_bounded_with(
        &initial,
        &config,
        &factory,
        |_| true,
        |batch| {
            Ok(evaluate_sequential(batch, |graph| {
                let (parent, child) = graph.edges[0];
                let fitness = match (
                    graph.nodes[parent].name.as_str(),
                    graph.nodes[child].name.as_str(),
                ) {
                    ("scaling", "logit") => -0.9722633744855969,
                    ("scaling", "knn") | ("normalization", "knn") => -0.9723691945914168,
                    ("normalization", "logit") => -1.0,
                    names => panic!("Operation exchanged outside its group: {names:?}"),
                };
                Ok(fitness)
            }))
        },
    );
    assert!(report.evaluations.iter().any(|entry| {
        entry.parent_id.is_some() && !initial.contains(&entry.graph) && entry.fitness.is_ok()
    }));
    assert!(report.rejected_graphs.is_empty());
    assert_eq!(report.counts.attempted, 12);
    assert_eq!(report.evolution_steps, 5);
}

#[test]
fn cached_restarts_match_fresh_parallel_and_sequential_runs() {
    use irongolem::golem::optimisers::genetic::{CpuEvaluator, EvaluationCache};
    use std::collections::HashSet;

    let graphs: Vec<_> = (0..20).map(graph_named).collect();
    let space: Vec<_> = graphs
        .iter()
        .map(|graph| IndexedGraph {
            graph,
            edits: vec![("replace", (0..graphs.len()).collect())],
        })
        .collect();
    let mut cache = EvaluationCache::new("fixed fit seed");
    assert!(CpuEvaluator::new(0).is_err());
    let pool = CpuEvaluator::new(2).unwrap();
    let objective = |graph: &ConvertedGraph| Ok(graph.nodes[0].name.parse::<f64>().unwrap());
    let mut dispatched = HashSet::new();
    for restart in 1..=5 {
        let config = SearchConfig {
            seed: restart,
            ..config(12, 20)
        };
        let fresh = optimise_bounded_distinct(
            &space,
            &[0, 1],
            &config,
            |_| true,
            |batch| Ok(evaluate_sequential(batch, objective)),
        )
        .unwrap();
        let actual = optimise_bounded_distinct(
            &space,
            &[0, 1],
            &config,
            |_| true,
            |batch| {
                cache.evaluate_batch(&"fixed fit seed", restart, batch, |missing| {
                    assert_eq!(restart, 1);
                    assert!(!missing.is_empty());
                    for request in missing {
                        assert!(dispatched.insert(request.graph.nodes[0].name.clone()));
                    }
                    let mut results = pool.evaluate(missing, objective);
                    results.reverse();
                    Ok(results)
                })
            },
        )
        .unwrap();
        assert_eq!(actual, fresh);
    }
    assert_eq!(dispatched.len(), graphs.len());
}

#[test]
fn cache_misses_retry_failures_and_rebind_hits_by_request_id() {
    use irongolem::golem::optimisers::genetic::{EvaluationCache, EvaluationRequest};
    let mut cache = EvaluationCache::new(42);
    let request = |id, g| EvaluationRequest {
        id,
        graph: graph_named(g),
    };
    let cold = [request(2, 0), request(1, 1), request(4, 2)];
    let results = cache
        .evaluate_batch(&42, 1, &cold, |_| {
            Ok(vec![
                EvaluationResult {
                    id: 1,
                    fitness: Err("failed".into()),
                },
                EvaluationResult {
                    id: 4,
                    fitness: Ok(f64::NAN),
                },
                EvaluationResult {
                    id: 2,
                    fitness: Ok(-0.9317292281383386),
                },
            ])
        })
        .unwrap();
    assert!(results[1].fitness.is_err());
    let warm = [request(8, 1), request(5, 0), request(7, 2)];
    let results = cache
        .evaluate_batch(&42, 2, &warm, |missing| {
            assert_eq!(missing.iter().map(|r| r.id).collect::<Vec<_>>(), [8, 7]);
            Ok(evaluate_sequential(missing, |_| Ok(0.25)))
        })
        .unwrap();
    assert_eq!(results.iter().map(|r| r.id).collect::<Vec<_>>(), [8, 5, 7]);
    assert_eq!(results[1].fitness, Ok(-0.9317292281383386));
    let hit = cache.lookup(&42, 5, &warm[1]).unwrap();
    assert_eq!(
        (hit.source_restart, hit.source_id, hit.result.id),
        (1, 2, 5)
    );
    assert!(cache.lookup(&43, 5, &warm[1]).is_none());
    assert!(cache.lookup(&42, 1, &warm[1]).is_none());
    assert!(cache.lookup(&42, 1, &warm[0]).is_none());
    assert!(cache.evaluate_batch(&43, 5, &warm, |_| panic!()).is_err());
}

#[test]
fn malformed_dispatch_does_not_seed_the_cache() {
    use irongolem::golem::optimisers::genetic::{EvaluationCache, EvaluationRequest};
    let requests = [0, 1].map(|id| EvaluationRequest {
        id,
        graph: graph_named(id),
    });
    let mut cache = EvaluationCache::new(1);
    let duplicate = [requests[0].clone(), requests[0].clone()];
    assert!(cache
        .evaluate_batch(&1, 1, &duplicate, |_| panic!())
        .is_err());
    assert!(cache
        .evaluate_batch(&1, 1, &[], |_| panic!())
        .unwrap()
        .is_empty());
    for ids in [vec![0], vec![0, 0], vec![0, 2]] {
        assert!(cache
            .evaluate_batch(&1, 1, &requests, |_| Ok(ids
                .into_iter()
                .map(|id| EvaluationResult {
                    id,
                    fitness: Ok(0.)
                })
                .collect()))
            .is_err());
        assert!(cache.lookup(&1, 2, &requests[0]).is_none());
    }
    assert!(cache
        .evaluate_batch(&1, 1, &requests, |_| Err("interrupted".into()))
        .is_err());
    assert!(cache.lookup(&1, 2, &requests[0]).is_none());
}

#[test]
fn cache_identity_includes_topology_and_parameters_and_keeps_first_payload() {
    use irongolem::golem::optimisers::genetic::{EvaluationCache, EvaluationRequest};
    let mut cache = EvaluationCache::new("fixture");
    let mut request = EvaluationRequest {
        id: 3,
        graph: starting_graph(&fixture(), "shared-parent"),
    };
    let result = EvaluationResult {
        id: 12,
        fitness: Ok(0.5),
    };
    assert!(!cache.record(&"other", 1, &request.graph, &result, vec![1]));
    assert!(cache.record(&"fixture", 1, &request.graph, &result, vec![1]));
    assert!(!cache.record(&"fixture", 2, &request.graph, &result, vec![0]));
    let hit = cache.lookup(&"fixture", 3, &request).unwrap();
    assert_eq!((hit.source_id, hit.result.id), (12, 3));
    assert_eq!(hit.payload, &[1]);
    let original = request.graph.clone();
    request.graph.nodes[0]
        .params
        .insert("new".into(), Value::from(2));
    assert!(cache.lookup(&"fixture", 3, &request).is_none());
    request.graph = original;
    request.graph.edges.pop();
    assert!(cache.lookup(&"fixture", 3, &request).is_none());
}
