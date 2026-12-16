use super::*;
use irongolem::golem::optimisers::{
    GPAlgorithmParameters, GraphGenerationParams, GraphRequirements, OptNodeFactory,
};
use irongolem::{GraphDelegate, LinkedGraphNode as Node};
use std::sync::{Mutex, RwLock};

type Link = Arc<RwLock<Node>>;

// Include order and the child index. Both are observable even when graphs compare equal.
fn snapshot(g: &GraphDelegate) -> Vec<String> {
    let nodes = g.nodes();
    let id = |n: &Link| nodes.iter().position(|m| Arc::ptr_eq(m, n));
    let describe = |n: &Link| {
        let n = n.read().unwrap();
        (
            format!("{:?}", n.content),
            n.nodes_from.iter().map(id).collect::<Vec<_>>(),
        )
    };
    nodes
        .iter()
        .map(|n| {
            let children: Vec<_> = g
                .node_children(n)
                .iter()
                .map(|c| (id(c), describe(c)))
                .collect();
            format!("{:?} {children:?}", describe(n))
        })
        .collect()
}

fn params() -> GPAlgorithmParameters {
    GPAlgorithmParameters::new(1)
        .with_mutation_types(vec![MutationTypesEnum::SingleChange])
        .with_mutation_prob(1.)
        .with_random_seed(73)
}

fn fork() -> GraphDelegate {
    let leaf = Node::from_name("a");
    let left = Node::with_parents("b", vec![leaf.clone()]);
    let right = Node::with_parents("b", vec![leaf]);
    let g = GraphDelegate::new(Node::with_parents("c", vec![right, left]));
    for (i, n) in g.nodes().iter().enumerate() {
        let mut node = n.write().unwrap();
        node.content.extra.insert("original".into(), i.into());
        node.content
            .params
            .insert("p".into(), serde_json::json!([i, true]));
    }
    g
}

#[test]
fn matches_linked_updates_including_order_and_factory_state() {
    let shared = fork();
    let repeated = fork();
    let duplicate = repeated.nodes()[1].clone();
    repeated.nodes()[0]
        .write()
        .unwrap()
        .nodes_from
        .push(duplicate);
    let edited = fork();
    edited.nodes()[0].write().unwrap().nodes_from.reverse();
    let multiple = GraphDelegate::with_roots(vec![Node::from_name("a"), Node::from_name("b")]);
    let generation = || {
        let mut g = GraphGenerationParams::new(vec![]);
        g.node_factory = Arc::new(OptNodeFactory::from_operation_groups(vec![
            vec!["a".into(), "x".into(), "y".into()],
            vec!["b".into(), "c".into(), "z".into()],
        ]));
        g.verifier = Arc::new(|_| true);
        g
    };
    let p = params();
    let rng = GeneticRng::from_parameters(&p);
    let oracle = generation();
    let op = Mutation::new(p.clone(), GraphRequirements::default(), generation());
    for graph in [shared, repeated, edited, multiple, GraphDelegate::empty()] {
        let before = snapshot(&graph);
        let parent = Individual::new(Arc::new(graph));
        for _ in 0..64 {
            rng.random_choice(&p.mutation_types);
            rng.gen_f64();
            // Repeat 020's draw and exchange loop independently of choose_exchange.
            let mut expected = parent.graph.deep_clone();
            let mut indices: Vec<_> = (0..expected.length()).collect();
            rng.shuffle(&mut indices);
            let original = expected.nodes();
            for i in indices {
                if let Some(new) = oracle.node_factory.exchange_node(&original[i]) {
                    expected.update_node(&original[i], &new);
                    break;
                }
            }
            let actual = op.call_population(vec![parent.clone()]);
            assert_eq!(actual.len(), usize::from(expected != *parent.graph));
            if let Some(child) = actual.first() {
                assert_eq!(snapshot(&expected), snapshot(&child.graph));
                assert_eq!(child.graph.root_nodes().len(), expected.root_nodes().len());
                assert_eq!(child.parents()[0].uid, parent.uid);
                assert!(!child.fitness.is_valid());
                assert_isolated(&parent.graph.nodes(), &child.graph.nodes());
            }
        }
        assert_eq!(before, snapshot(&parent.graph));
    }
}

fn assert_isolated(a: &[Link], b: &[Link]) {
    for n in a {
        for m in b {
            assert!(!Arc::ptr_eq(n, m));
            assert_ne!(n.read().unwrap().uid, m.read().unwrap().uid);
        }
    }
}

#[test]
fn verifier_can_keep_a_rejected_attempt_and_edit_a_no_exchange_candidate() {
    let parent = Individual::new(Arc::new(fork()));
    let before = snapshot(&parent.graph);
    let retained = Arc::new(Mutex::new(Vec::new()));
    let rejected = retained.clone();
    let mut generation = GraphGenerationParams::new(vec![]);
    generation.verifier = Arc::new(move |g| {
        let nodes = g.nodes();
        let mut seen = rejected.lock().unwrap();
        if seen.is_empty() {
            nodes[2].write().unwrap().content.name = "rejected".into();
            *seen = nodes;
            return false;
        }
        assert_isolated(&seen, &nodes);
        assert_eq!(nodes[2].read().unwrap().content.name, "a");
        nodes[2].write().unwrap().content.name = "accepted".into();
        true
    });
    let op = Mutation::new(params(), GraphRequirements::default(), generation);
    let rows = op.call_population(vec![parent.clone(), parent.clone()]);
    assert_eq!(rows.len(), 2);
    let a = rows[0].graph.nodes();
    let b = rows[1].graph.nodes();
    assert_isolated(&a, &b);
    a[2].write().unwrap().content.extra.clear();
    a[1].write().unwrap().nodes_from.clear();
    assert_eq!(b[2].read().unwrap().content.name, "accepted");
    assert_eq!(b[2].read().unwrap().content.extra.len(), 1);
    assert_eq!(b[1].read().unwrap().nodes_from.len(), 1);
    assert_eq!(before, snapshot(&parent.graph));
    assert_eq!(
        retained.lock().unwrap()[2].read().unwrap().content.name,
        "rejected"
    );
}

#[test]
fn default_verifier_rejects_disconnected_nodes_and_preserves_no_ops() {
    let disconnected = GraphDelegate::with_roots(vec![Node::from_name("a"), Node::from_name("b")]);
    for (g, choices) in [(disconnected, vec!["d".into()]), (fork(), vec![])] {
        let op = Mutation::new(
            params(),
            GraphRequirements::default(),
            GraphGenerationParams::new(choices),
        );
        assert!(op
            .call_population(vec![Individual::new(Arc::new(g))])
            .is_empty());
    }
}

#[test]
fn default_rules_and_explicit_verification_agree_on_small_dags() {
    use irongolem::golem::optimisers::default_graph_verifier;
    let default = default_graph_verifier();
    let mut explicit = GraphGenerationParams::new(vec!["z".into()]);
    explicit.verifier = Arc::new(move |g| default(g));
    let op = |generation| {
        let mut p = params();
        p.max_num_of_operator_attempts = 1;
        Mutation::new(p, GraphRequirements::default(), generation)
    };
    let builtin = op(GraphGenerationParams::new(vec!["z".into()]));
    let checked = op(explicit);
    // All edge subsets of a topologically ordered five-node graph.
    for mask in 0..1024 {
        let nodes: Vec<_> = (0..5).map(|_| Node::from_name("a")).collect();
        let mut bit = 1;
        for (i, node) in nodes.iter().enumerate() {
            for p in &nodes[..i] {
                if mask & bit != 0 {
                    node.write().unwrap().nodes_from.push(p.clone());
                }
                bit <<= 1;
            }
        }
        let parent = Individual::new(Arc::new(GraphDelegate::with_roots(nodes)));
        let observe = |m: &Mutation| {
            m.call_population(vec![parent.clone()])
                .first()
                .map(|c| snapshot(&c.graph))
        };
        assert_eq!(observe(&builtin), observe(&checked), "mask {mask}");
    }
}

#[test]
fn mixed_population_retries_do_not_share_links_or_reorder_draws() {
    use std::sync::atomic::{AtomicUsize, Ordering};
    let parents: Vec<_> = (0..5)
        .map(|_| {
            let repeated = fork();
            let dup = repeated.nodes()[1].clone();
            repeated.nodes()[0].write().unwrap().nodes_from.push(dup);
            [
                fork(),
                GraphDelegate::new(Node::from_name("a")),
                repeated,
                GraphDelegate::empty(),
                GraphDelegate::with_roots(vec![Node::from_name("a"), Node::from_name("b")]),
            ]
        })
        .flatten()
        .map(|g| Individual::new(Arc::new(g)))
        .collect();
    let op = || {
        let calls = AtomicUsize::new(0);
        let mut generation = GraphGenerationParams::new(vec!["x".into(), "y".into()]);
        generation.verifier = Arc::new(move |g| {
            if calls.fetch_add(1, Ordering::Relaxed) % 2 == 0 {
                if let Some(first) = g.nodes().first() {
                    first.write().unwrap().nodes_from.clear();
                }
                return false;
            }
            true
        });
        Mutation::new(params(), GraphRequirements::default(), generation)
    };
    let batch = op().call_population(parents.clone());
    let single = op();
    let separate: Vec<_> = parents
        .iter()
        .flat_map(|p| single.call_population(vec![p.clone()]))
        .collect();
    assert_eq!(batch.len(), 20);
    assert_eq!(batch.len(), separate.len());
    for (a, b) in batch.iter().zip(&separate) {
        assert_eq!(a.parents()[0].uid, b.parents()[0].uid);
        assert_eq!(snapshot(&a.graph), snapshot(&b.graph));
        assert_isolated(&a.graph.nodes(), &a.parents()[0].graph.nodes());
    }
    for pair in batch.windows(2) {
        assert_isolated(&pair[0].graph.nodes(), &pair[1].graph.nodes());
    }
}
