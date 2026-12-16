use std::sync::{Arc, Mutex};

use irongolem::golem::dag::{ConvertedGraph, Graph, GraphDelegate, LinkedGraphNode as Node};
use irongolem::golem::optimisers::{
    fitness::{Fitness, SingleObjFitness},
    genetic::{
        gp_operators::replace_subtrees,
        operators::{
            base_mutations::MutationTypesEnum::{SingleAdd, SingleDrop, SingleEdge},
            crossover::{Crossover, CrossoverTypesEnum},
            mutation::Mutation,
        },
        params::{GPAlgorithmParameters, GraphGenerationParams, GraphRequirements},
    },
    history::Individual,
};

fn parent(name: &str) -> Individual {
    let source = Node::from_name("x");
    let left = Node::with_parents("l", vec![source.clone()]);
    let right = Node::with_parents("r", vec![source]);
    let root = Node::with_parents(name, vec![left, right]);
    Individual::with_fitness(
        Arc::new(GraphDelegate::new(root)),
        Fitness::Single(SingleObjFitness::new(Some(1.0), &[])),
    )
}

fn snapshot(graph: &GraphDelegate) -> String {
    let nodes = graph.nodes();
    let children: Vec<Vec<_>> = nodes
        .iter()
        .map(|n| {
            graph
                .node_children(n)
                .iter()
                .map(|child| nodes.iter().position(|x| Arc::ptr_eq(child, x)))
                .collect()
        })
        .collect();
    assert!(
        children.iter().flatten().all(Option::is_some),
        "node_children returned a node outside the graph"
    );
    let ordered = ConvertedGraph::from_graph(graph).unwrap();
    format!("{ordered:?}{children:?}")
}

fn isolated(a: &GraphDelegate, b: &GraphDelegate) {
    let nodes = b.nodes();
    for x in a.nodes() {
        let guard = x.read().unwrap();
        assert!(nodes
            .iter()
            .all(|n| !Arc::ptr_eq(n, &x) && n.read().unwrap().uid != guard.uid));
    }
}

#[test]
fn seeded_structural_edits_preserve_ordered_graphs() {
    let a = parent("a");
    let b = parent("b");
    let original = [snapshot(&a.graph), snapshot(&b.graph)];
    let mut digest = 0xcbf29ce484222325_u64;
    let mut record = |child: &Individual| {
        assert!(!child.fitness.is_valid());
        isolated(&child.graph, &a.graph);
        isolated(&child.graph, &b.graph);
        let op = child.parent_operator.as_ref().unwrap();
        for byte in op.operators.bytes().chain(snapshot(&child.graph).bytes()) {
            digest = (digest ^ u64::from(byte)).wrapping_mul(0x100000001b3);
        }
    };
    for seed in 0..32 {
        let params = GPAlgorithmParameters::default()
            .with_random_seed(seed)
            .with_mutation_prob(1.0)
            .with_crossover_prob(1.0)
            .with_crossover_types(vec![CrossoverTypesEnum::Subtree]);
        let generation = GraphGenerationParams::new(vec!["u".into(), "v".into()]);
        let req = GraphRequirements::default();
        for op in [SingleAdd, SingleDrop, SingleEdge] {
            let mutation = Mutation::new(
                params.clone().with_mutation_types(vec![op]),
                req.clone(),
                generation.clone(),
            );
            let children = mutation.call_population(vec![a.clone(), b.clone()]);
            assert!(!children.is_empty());
            for child in children {
                record(&child);
                assert_eq!(child.parents().len(), 1);
            }
        }
        let crossover = Crossover::new(params, req, generation);
        let children = crossover.call(vec![a.clone(), b.clone(), a.clone()]);
        assert_eq!(children[2].uid, a.uid);
        isolated(&children[0].graph, &children[1].graph);
        for child in &children[..2] {
            record(child);
            assert_eq!(
                child.parent_operator.as_ref().unwrap().parent_uids,
                [a.uid.clone(), b.uid.clone()]
            );
        }
        children[0].graph.nodes()[0]
            .write()
            .unwrap()
            .content
            .name
            .clear();
        assert_eq!(original, [snapshot(&a.graph), snapshot(&b.graph)]);
        assert!(a.fitness.is_valid() && b.fitness.is_valid());
    }
    // The 022 snapshots included 40 deleted children in SingleDrop results.
    assert_eq!(digest, 0xd7b48add463a19c9);
}

#[test]
fn verifier_rejections_keep_each_attempt_private() {
    let a = parent("a");
    let b = parent("b");
    let original = [snapshot(&a.graph), snapshot(&b.graph)];
    let held = Arc::new(Mutex::new(Vec::new()));
    let mut generation = GraphGenerationParams::new(vec!["new".into()]);
    let seen = held.clone();
    generation.verifier = Arc::new(move |graph| {
        for node in graph.nodes() {
            node.write().unwrap().content.name.push('!');
            seen.lock().unwrap().push(node);
        }
        false
    });
    let params = GPAlgorithmParameters {
        max_num_of_operator_attempts: 3,
        ..GPAlgorithmParameters::default()
            .with_random_seed(77)
            .with_mutation_prob(1.0)
            .with_mutation_types(vec![SingleAdd])
            .with_crossover_prob(1.0)
            .with_crossover_types(vec![CrossoverTypesEnum::Subtree])
    };
    let mutation = Mutation::new(
        params.clone(),
        GraphRequirements::default(),
        generation.clone(),
    );
    assert!(mutation.call_population(vec![a.clone()]).is_empty());
    assert_eq!(held.lock().unwrap().len(), 15);
    let crossover = Crossover::new(params, GraphRequirements::default(), generation);
    let result = crossover.call(vec![a.clone(), b.clone()]);
    assert_eq!(result[0].uid, a.uid);
    assert_eq!(result[1].uid, b.uid);
    let seen = held.lock().unwrap();
    assert!(seen.len() > 15);
    assert!(seen
        .iter()
        .all(|n| n.read().unwrap().content.name.matches('!').count() == 1));
    assert_eq!(original, [snapshot(&a.graph), snapshot(&b.graph)]);
}

#[test]
fn one_sided_depth_limit_and_shared_ancestor_pruning() {
    let mut a = parent("a").graph.deep_clone();
    let mut b = parent("b").graph.deep_clone();
    let before = snapshot(&b);
    let left = a.nodes()[1].clone();
    let tip = b.nodes()[2].clone();
    replace_subtrees(&mut a, &mut b, &left, &tip, 1, 2, 3);
    assert_eq!(snapshot(&b), before);
    assert_eq!(
        ConvertedGraph::from_graph(&a).unwrap().edges,
        [(1, 0), (2, 0)]
    );
    isolated(&a, &b);
}

#[test]
fn edits_preserve_child_order_across_packed_and_map_storage() {
    for size in [4, 63, 64, 65, 128] {
        let source = Node::from_name("x");
        let mut children: Vec<_> = (0..size)
            .map(|_| Node::with_parents("branch", vec![source.clone()]))
            .collect();
        let mut graph = GraphDelegate::with_roots(children.clone());
        let last = Node::from_name("extra");
        graph.add_node(last.clone());
        graph.connect_nodes(&source, &last);
        graph.connect_nodes(&source, &last);
        children.push(last);
        let first = children.remove(0);
        graph.disconnect_nodes(&source, &first, false);
        graph.connect_nodes(&source, &first);
        children.push(first);
        let actual = graph.node_children(&source);
        assert_eq!(actual.len(), children.len());
        assert!(actual.iter().zip(&children).all(|(a, b)| Arc::ptr_eq(a, b)));
        graph.delete_subtree(&children[0]);
        assert!(graph.node_children(&source).is_empty());
        assert!(graph.get_edges().is_empty());
    }
}

#[test]
fn subtree_update_copies_each_donor_once_and_keeps_repeated_links() {
    let source = Node::from_name("x");
    let arm = Node::with_parents("arm", vec![source.clone(), source.clone()]);
    let donor = Node::with_parents("merge", vec![arm, source.clone()]);
    let mut target = parent("target").graph.deep_clone();
    let root = target.root_node().unwrap();
    target.update_subtree(&root, &donor);
    let nodes = target.nodes();
    assert_eq!(
        ConvertedGraph::from_graph(&target).unwrap().edges,
        [(1, 0), (2, 0), (2, 1), (2, 1)]
    );
    let children = target.node_children(&nodes[2]);
    assert_eq!(children.len(), 2);
    assert!(Arc::ptr_eq(&children[0], &nodes[0]));
    assert!(Arc::ptr_eq(&children[1], &nodes[1]));
    isolated(&target, &GraphDelegate::new(donor));
    source.write().unwrap().content.name.clear();
    assert_eq!(nodes[2].read().unwrap().content.name, "x");
}

#[test]
fn insertion_no_op_respects_depth_and_missing_operations() {
    let a = parent("a");
    let params = GPAlgorithmParameters::default()
        .with_random_seed(1)
        .with_mutation_types(vec![SingleAdd])
        .with_mutation_prob(1.0);
    for (max_depth, names) in [(3, vec!["new".into()]), (10, vec![])] {
        let req = GraphRequirements {
            max_depth,
            ..Default::default()
        };
        let mutation = Mutation::new(params.clone(), req, GraphGenerationParams::new(names));
        assert!(mutation.call_population(vec![a.clone()]).is_empty());
    }
}

#[test]
fn structural_search_preserves_ordered_requests_and_mixed_lineage() {
    use irongolem::golem::optimisers::{
        EvoGraphOptimizer, Inheritance, MultiObjectiveEvaluator, MultiObjectiveResult, Objective,
    };
    use std::collections::HashMap;

    fn lineage(ind: &Individual, trace: &mut String) {
        if let Some(id) = ind.metadata.get("evaluation_id") {
            trace.push_str(&format!("#{id}"));
            return;
        }
        // A crossover product can be mutated before it receives a score.
        let op = ind.parent_operator.as_ref().unwrap();
        assert_eq!(op.type_, "crossover");
        trace.push_str(&snapshot(&ind.graph));
        for parent in op.parents() {
            lineage(parent, trace);
        }
    }

    // Frozen with the unmodified 022 library. The fixture scores graph
    // structure only, so every node label and arity is admissible.
    for (mutation, crossover, expected) in [
        (true, false, 0x4415705720b899c1),
        (false, true, 0x7d72ad5830661ba9),
        (true, true, 0x41ba923e25a83458),
    ] {
        let objective = Objective::multi_objective(
            HashMap::from([("edges".into(), "edges".into())]),
            HashMap::from([("nodes".into(), "nodes".into())]),
        );
        let params = GPAlgorithmParameters::new(8)
            .with_inheritance(Inheritance::SteadyState)
            .with_random_seed(17)
            .with_mutation_types(vec![SingleAdd, SingleEdge, SingleDrop])
            .with_mutation_prob(u8::from(mutation).into())
            .with_crossover_types(vec![CrossoverTypesEnum::Subtree])
            .with_crossover_prob(u8::from(crossover).into());
        let parents = (0..8).map(|i| parent(&format!("r{i}")).graph).collect();
        let mut opt = EvoGraphOptimizer::new(
            objective.clone(),
            Some(parents),
            GraphRequirements {
                num_of_generations: Some(3),
                timeout: None,
                ..Default::default()
            },
            GraphGenerationParams::new(vec!["u".into(), "v".into()]),
            params,
        );
        let mut trace = String::new();
        let mut eval = MultiObjectiveEvaluator::external(&objective, 3, |batch| {
            Ok(batch
                .requests
                .iter()
                .map(|r| {
                    trace.push_str(&format!("{}{:?}", r.id, r.graph));
                    MultiObjectiveResult {
                        id: r.id,
                        fitness: Ok(vec![r.graph.edges.len() as f64, r.graph.nodes.len() as f64]),
                    }
                })
                .collect())
        })
        .unwrap();
        let front = opt.optimise_batched(&mut eval).unwrap();
        assert_eq!(eval.counts().failed, 0);
        drop(eval);
        let history = opt.history().unwrap();
        assert_eq!(history.generations.len(), 5);
        let mut ids = HashMap::new();
        for (generation, archive) in history.generations.iter().zip(&history.archive_history) {
            for ind in &generation.individuals {
                lineage(ind, &mut trace);
                ids.insert(
                    ind.uid.as_str(),
                    ind.metadata["evaluation_id"].as_u64().unwrap(),
                );
                trace.push_str(&snapshot(&ind.graph));
                trace.push_str(&format!("{:?}", ind.fitness.values()));
                if let Some(op) = &ind.parent_operator {
                    trace.push_str(&op.operators);
                    for p in op.parents() {
                        lineage(p, &mut trace);
                    }
                }
            }
            for uid in archive {
                trace.push_str(&format!("@{}", ids[uid.as_str()]));
            }
        }
        assert!(history
            .archive_history
            .last()
            .unwrap()
            .iter()
            .eq(front.iter().map(|i| &i.uid)));
        let digest = trace.bytes().fold(0xcbf29ce484222325_u64, |state, b| {
            (state ^ u64::from(b)).wrapping_mul(0x100000001b3)
        });
        assert_eq!(
            digest, expected,
            "mutation={mutation} crossover={crossover}"
        );
    }
}
