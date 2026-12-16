# Planning evidence

The irongolem knowledge graph was unavailable. The FEDOT graph helped locate
entry points. The pinned source and the probes below establish the behavior.

## FEDOT fitting and scoring

The pinned `Pipeline.fit(TensorData)` reached
`FedotPreprocessingStrategy.fit` when fitting `scaling → logit`. Its
`EncodedInvariantImplementation._reasonability_check` treated a
`torch.Tensor` as a pandas object and raised
`AttributeError: 'Tensor' object has no attribute 'iloc'`. Both required
preprocessors use that strategy. The tensor-native `optional_preprocessing`
operation has a different operation name and configuration. It would change
the agreed search space. [Operation registry][preprocessors] ·
[Legacy transformation][transformation]

A standalone preflight ran at clean detached FEDOT and GOLEM pins on Python
3.10.18 with scikit-learn 1.6.1. It restored and verified the pipelines with
FEDOT, then called `Operation.fit` and `Operation.predict` over legacy
`InputData`, using FEDOT's `DataMerger` between the two nodes. All four
graphs fit and produced 36 validation labels with preserved row IDs.
FEDOT's native weighted F1 agreed with an independent scikit-learn rescore to
within `1e-8` in each case. The `logit(C=0.75)` case also passed. The
native verifier rejected a preprocessor at the root and a `logit(C=-1.0)`
pipeline raised a fitting error.

| Graph with pinned defaults | Direct validation fitness |
| --- | ---: |
| `scaling → logit` | -0.9722633744855969 |
| `scaling → knn` | -0.9723691945914168 |
| `normalization → logit` | -1.0 |
| `normalization → knn` | -0.9723691945914168 |

T003 can use these values to test mutation independently of the Python child.

The preflight also used the holdout once to check the scoring path with a
starting graph fixed in advance. That score does not enter the pilot
comparison or any design decision. The live acceptance test must show that
the winner is selected from validation fitness before test prediction.
The preflight exercised direct FEDOT calls. The Rust-to-Python comparison
still needs implementation.

Call `F1.metric` after prediction. Its decorator makes the value negative.
`F1.get_value` can catch exceptions and return a default of zero. Calling the
metric directly lets the evaluator distinguish a real zero score, an
exception, and a non-finite result. The pilot's adapter connects two registered
FEDOT operations and leaves all estimator and metric code in FEDOT.
[Pipeline adapter][adapter] · [Operation][operation] · [DataMerger][merger] ·
[F1][metric]

## Bounded search and comparison

With the four operations supplied in spec order, a temporary harness fed the
direct FEDOT validation fitnesses into the current Rust bounded optimizer.
Seeds 1, 2 and 3 all stopped with `NoValidOffspring` after evaluating their
initial populations. The Rust node factory tries flat operation replacements,
so a preprocessor can replace the root classifier or the reverse. Scope the
node factory's exchange to operations in the caller's group and leave DAG and
pilot shape verification in place. Configure GOLEM's factory with the same
two groups using its existing `exchange_node` hook. Reuse the bounded
optimizer's selection and ranking.

The Python reference uses GOLEM's sequential dispatcher. Its evaluation work
includes graph adaptation and cleanup, including garbage collection. Keep
that work in the dispatcher timing and compare quality and fit counts before
attributing any observed difference to evolution. The existing
`benchmarks/bench_custom.py` already demonstrates truncating a prospective
batch before submission, preserving cleanup, and counting
`_evolve_population` calls. [GOLEM factory][factory] ·
[GOLEM optimizer][optimizer] · [GOLEM dispatcher][dispatcher]

## Request exchange

Use a persistent Python child and the existing JSON representation of
`ConvertedGraph`. A process makes the evaluator's lifetime explicit,
including terminating a hung call. A persistent child keeps Python startup
outside the per-evaluation timing. The CLI has one worker, which is enough
to exercise one full search and measure the handoff.

[preprocessors]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/repository/data/data_operation_repository.json#L302
[transformation]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/operations/evaluation/operation_implementations/implementation_interfaces.py#L65
[adapter]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/pipelines/adapters.py#L12
[operation]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/operations/operation.py#L85
[merger]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/data/merge/data_merger.py#L27
[metric]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/composer/metrics.py#L223
[factory]: https://github.com/aimclub/GOLEM/blob/2ee6d82b9e4846598020e39d5f052bef2669a7e7/golem/core/optimisers/opt_node_factory.py#L10
[optimizer]: https://github.com/aimclub/GOLEM/blob/2ee6d82b9e4846598020e39d5f052bef2669a7e7/golem/core/optimisers/genetic/gp_optimizer.py
[dispatcher]: https://github.com/aimclub/GOLEM/blob/2ee6d82b9e4846598020e39d5f052bef2669a7e7/golem/core/optimisers/genetic/evaluation.py
