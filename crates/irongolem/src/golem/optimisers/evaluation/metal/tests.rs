use super::*;
use crate::golem::dag::{ConvertedGraph, ConvertedNode};
use crate::golem::optimisers::EvaluationRequest;

fn graph(names: &[&str], edges: &[(usize, usize)]) -> EvaluationRequest {
    EvaluationRequest {
        id: 8,
        graph: ConvertedGraph {
            nodes: names
                .iter()
                .map(|name| ConvertedNode {
                    name: name.to_string(),
                    params: Default::default(),
                })
                .collect(),
            edges: edges.to_vec(),
        },
    }
}

fn evaluate(req: EvaluationRequest, samples: Vec<[f32; 2]>) -> Result<Vec<f64>, String> {
    let names = ["loss".into(), "complexity".into()];
    let batch = MultiObjectiveBatch {
        requests: &[req],
        metric_names: &names,
        quality_count: 1,
    };
    let results = RegressionData::new(samples)?.evaluate_cpu(&CpuEvaluator::new(2)?, batch)?;
    assert_eq!(results[0].id, 8);
    results.into_iter().next().unwrap().fitness
}

#[test]
fn shared_parents_and_noncommutative_edges() {
    // At x=2 the two branches give 8 and 5, so their difference is 3.
    let names = ["subtract", "increment", "double", "square"];
    let samples = vec![[2., 3.]; 513];
    assert_eq!(
        evaluate(
            graph(&names, &[(3, 1), (3, 2), (2, 0), (1, 0)]),
            samples.clone()
        )
        .unwrap(),
        [0., 4.]
    );
    assert_eq!(
        evaluate(graph(&names, &[(3, 1), (3, 2), (1, 0), (2, 0)]), samples).unwrap(),
        [36., 4.]
    );
}

#[test]
fn loss_and_complexity_match_the_arithmetic_example() {
    let samples = (-2..=2)
        .map(|x| [x as f32, (2 * x * x + 1) as f32])
        .collect::<Vec<_>>();
    for (names, loss) in [
        (vec!["square"], 11.8),
        (vec!["square", "double"], 1.),
        (vec!["square", "double", "increment"], 0.),
    ] {
        let edges = (1..names.len()).map(|i| (i - 1, i)).collect::<Vec<_>>();
        let row = evaluate(graph(&names, &edges), samples.clone()).unwrap();
        assert!((row[0] - loss).abs() < 1e-5);
        assert_eq!(row[1], names.len() as f64);
    }
}

#[test]
fn reject_invalid_data_and_graphs() {
    assert!(RegressionData::new(vec![]).is_err());
    assert!(RegressionData::new(vec![[f32::INFINITY, 1.]]).is_err());
    let mut unexpected = graph(&["double"], &[]);
    unexpected.graph.nodes[0]
        .params
        .insert("weight".into(), 1.into());
    for req in [
        unexpected,
        graph(&["bogus"], &[]),
        graph(&["add"], &[]),
        graph(&["square", "double", "increment"], &[(0, 1), (0, 2)]),
        graph(&["double", "square"], &[(0, 1), (1, 0)]),
        graph(
            &["square"; 33],
            &(1..33).map(|i| (i - 1, i)).collect::<Vec<_>>(),
        ),
    ] {
        assert!(evaluate(req, vec![[1., 0.]]).is_err());
    }
    assert!(evaluate(graph(&["square"], &[]), vec![[f32::MAX, 0.]]).is_err());
}

#[test]
fn checked_memory_includes_inputs_and_outputs() {
    // Two header words, two offsets, three operations, five pairs, one output pair.
    assert_eq!(required_bytes(1, 3, 5).unwrap(), 76);
    assert!(required_bytes(1, 3, usize::MAX).is_err());
    assert!(required_bytes(usize::MAX, 1, 1).is_err());
    assert!(required_bytes(1, u32::MAX as usize, 1).is_err());
}

#[test]
#[cfg(target_os = "macos")]
fn preflight_reserves_whole_pages_before_allocation() {
    // M3 Pro reported a 140812-byte estimate and a 147456-byte allocation.
    let bytes = required_bytes(256, 1664, 16384).unwrap();
    assert_eq!(bytes, 140812);
    assert!(runtime::page_budget(147455, 16384) < bytes);
    assert_eq!(runtime::page_budget(147456, 16384), 147456);
    assert_eq!(runtime::page_budget(1048576, 16384), 1048576);
}
