use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;

use irongolem::golem::optimisers::genetic::{
    ElitismTypesEnum, EvoGraphOptimizer, GPAlgorithmParameters, GraphGenerationParams,
    GraphRequirements, Inheritance, MutationTypesEnum, Selection, SelectionType,
};
use irongolem::golem::optimisers::objective::{Objective, ObjectiveEvaluate};
use test_support::fixtures::get_population;

#[test]
fn generational_inheritance_only_keeps_the_first_offspring() {
    let offspring = get_population();
    let params = GPAlgorithmParameters::new(3).with_selection_types(vec![SelectionType::Custom(
        Arc::new(|_, _| panic!("unneeded selection")),
    )]);
    assert_eq!(params.inheritance, Inheritance::Generational);
    let select = Selection::new(params, GraphRequirements::default());
    let survivors =
        Inheritance::Generational.select(&get_population(), offspring.clone(), 3, &select);
    assert_eq!(survivors, offspring[..3]);
}

#[test]
fn steady_state_selects_new_individuals_then_remaining_parents_by_uid() {
    let parents = get_population();
    let mut children = vec![parents[2].clone(), get_population()[0].clone()];
    children[0].native_generation = Some(7);
    let mut expected = children.clone();
    expected.extend([0, 1, 3, 4].map(|i| parents[i].clone()));
    let params = GPAlgorithmParameters::new(3).with_selection_types(vec![SelectionType::Custom(
        Arc::new(move |population, size| {
            assert_eq!(size, 3);
            assert_eq!(population, expected);
            assert_eq!(population[0].native_generation, Some(7));
            assert!(population.iter().all(|i| i.fitness.is_valid()));
            population.iter().rev().take(size).cloned().collect()
        }),
    )]);
    let select = Selection::new(params, GraphRequirements::default());
    let survivors = Inheritance::SteadyState.select(&parents, children, 3, &select);
    assert_eq!(survivors, [4, 3, 1].map(|i| parents[i].clone()));
}

#[test]
fn optimizer_applies_steady_state_after_scoring_and_before_elitism() {
    let objective = Objective::new(std::collections::HashMap::from([(
        "score".into(),
        "score".into(),
    )]))
    .with_evaluator("score", Arc::new(|_| 1.0));
    let calls = Arc::new(AtomicUsize::new(0));
    let seen = calls.clone();
    let choose = SelectionType::Custom(Arc::new(move |population, size| {
        let index = seen.fetch_add(1, Ordering::SeqCst);
        assert!(population.iter().all(|i| i.fitness.is_valid()));
        assert_eq!(size, 5);
        assert_eq!(population.len(), if index == 0 { 5 } else { 10 });
        population[..size].to_vec()
    }));
    let params = GPAlgorithmParameters::new(5)
        .with_inheritance(Inheritance::SteadyState)
        .with_selection_types(vec![choose])
        .with_random_seed(42)
        .with_mutation_types(vec![MutationTypesEnum::SingleChange])
        .with_mutation_prob(1.0)
        .with_crossover_prob(0.0)
        .with_elitism_type(ElitismTypesEnum::KeepNBest);
    let requirements = GraphRequirements {
        num_of_generations: Some(1),
        ..Default::default()
    };
    let mut opt = EvoGraphOptimizer::new(
        objective.clone(),
        Some(get_population().into_iter().map(|i| i.graph).collect()),
        requirements,
        GraphGenerationParams::new(vec!["new".into(), "alternative".into()]),
        params,
    );
    opt.optimise(&ObjectiveEvaluate::new(objective)).unwrap();
    let history = opt.history().unwrap();
    assert_eq!(calls.load(Ordering::SeqCst), 2);
    let parents = &history.generations[0].individuals;
    let survivors = &history.generations[1].individuals;
    assert_eq!(survivors.len(), 5);
    assert_eq!(survivors[0].uid, history.archive_history[0][0]);
    assert!(survivors[1..].iter().all(|i| !parents.contains(i)));
}
