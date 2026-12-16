use irongolem::golem::optimisers::{fibonacci_sequence, SequenceIterator};

#[test]
fn test_iterator_without_constraints() {
    let iterator = SequenceIterator::new(fibonacci_sequence, None, None, None);
    let values = std::array::from_fn(|_| iterator.next_value());
    assert_eq!(values, [0, 1, 1, 2, 3]);
}

#[test]
fn test_iterator_from_certain_index() {
    let iterator = SequenceIterator::new(fibonacci_sequence, Some(3), None, None);
    let values = std::array::from_fn(|_| iterator.next_value());
    assert_eq!(values, [3, 5, 8, 13, 21]);
}

#[test]
fn test_iterator_with_max_min_constraints() {
    let iterator = SequenceIterator::new(fibonacci_sequence, None, Some(25), Some(10));
    assert!(!iterator.has_prev());
    assert_eq!(iterator.next_value(), 13);
    assert_eq!(iterator.next_value(), 21);
    assert!(!iterator.has_next());
    assert!(iterator.has_prev());
}
