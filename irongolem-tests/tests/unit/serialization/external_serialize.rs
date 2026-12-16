use irongolem::golem::optimisers::OptHistory;
use irongolem::Graph;

#[test]
fn test_external_history_load() {
    let history = OptHistory::load(concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/tests/data/external_history_composite_bn_healthcare.json"
    ))
    .expect("load the original GOLEM history");

    assert_eq!(history.generations_count(), 52);
    assert_eq!(history.all_historical_fitness().len(), 502);
    for individual in history.generations.iter().flat_map(|g| &g.individuals) {
        assert!(individual.graph.length() > 0);
        if let Some(op) = &individual.parent_operator {
            assert!(matches!(
                op.type_.as_str(),
                "mutation" | "crossover" | "selection"
            ));
            assert_eq!(op.parents().len(), op.parent_uids.len());
            for (parent, uid) in op.parents().iter().zip(&op.parent_uids) {
                assert_eq!(&parent.uid, uid);
                assert!(parent.graph.length() > 0);
            }
        }
    }

    let winner = &history.final_choices().unwrap().individuals[0];
    assert!(winner.fitness.is_valid());
    assert_eq!(winner.parents().len(), 1);
}
