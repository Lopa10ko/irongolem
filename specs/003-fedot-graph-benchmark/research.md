# Planning evidence for DAG evaluation and the graph catalogue

The irongolem knowledge graph was unavailable. The FEDOT graph helped locate
the entry points, and the behavior below was checked against the exact
source revisions.

## DAG fitting parity

A standalone probe called the registered operations from the pinned FEDOT
and GOLEM checkouts. It compared two paths. The oracle constructed pipeline
nodes directly and joined known feature blocks in fixture order. The other
path restored an optimization graph with `PipelineAdapter`, visited each
shared node once, aligned rows, and called the pinned legacy `DataMerger`.
Both paths used the fit seed 42. Support-weighted F1 was also recomputed
independently from labels with scikit-learn.

| Case | Synthetic fixture | Steel Plates development fixture |
| --- | --- | --- |
| Five-node chain containing polynomial preprocessing | Equal root feature arrays and all 42 validation labels | Equal root feature arrays and all 388 validation labels |
| Polynomial starter | Equal root feature arrays and all 42 validation labels | Equal root feature arrays and all 388 validation labels |
| Independent branches | Equal after reversing and aligning one parent's rows | Equal after reversing and aligning one parent's rows |
| Shared ancestor | Equal after alignment and four fit calls for four nodes | Equal after alignment and four fit calls for four nodes |

Both branch cases showed different merged feature arrays when a parent's
rows were reversed and passed to the native merger without alignment.
Alignment recovered the oracle arrays exactly. The probe rejected a missing
parent row and a duplicate parent row. Each case repeated its score and
labels with the same seed. The Steel Plates worker received a file containing
the specified 1,164 train and 388 validation rows only. Its inputs did not
include the benchmark holdout.

The probe used Python 3.10.18, scikit-learn 1.6.1 and the pinned checkouts.
The script, development fixture and JSON records are in the local
`benchmarks/results/fedot-graph-benchmark-planning/` directory.
[Probe script](../../benchmarks/results/fedot-graph-benchmark-planning/dag-parity-probe.py) ·
[Synthetic result](../../benchmarks/results/fedot-graph-benchmark-planning/dag-parity.json) ·
[Steel Plates development result](../../benchmarks/results/fedot-graph-benchmark-planning/dag-parity-steel.json)

## Pinned evaluator decision

The prior pilot found a type mismatch in `Pipeline.fit(TensorData)` for the
legacy preprocessors at this pin. The registered `Operation.fit` and
`Operation.predict` calls on tabular `InputData` fit and score the required
DAGs in the probe. Reuse those operations and the native verifier, adapter,
parent order, merger and metric.

The legacy merger filters by common row membership and concatenates blocks
in the order it receives. Explicit alignment is necessary when a branch
reorders its output. The synthetic and Steel Plates probes used the same
alignment rule. The first implementation step must cover this through
the production evaluator and include wrong target associations and
unexpected scoring targets in its failure tests.
[Pinned operations][operations] · [Pinned parent ordering][order] ·
[Pinned row merger][merger] · [Pilot evidence](../002-fedot-classification-pilot/research.md)

## Shared search policy decision

Use a versioned catalogue of legal graph edits so both drivers sample from
the same outcomes. A model-free reachability probe enumerated all 1,110
graphs under the spec and showed that all can be reached from the six
starters using replacement, insertion, removal and branch edits. The
probe found both a novel deeper chain and a novel branching edit directly
from the starters. None of the 14,618 directed edits compared equal to
its parent under pinned GOLEM's native equality check. Formal tests will
regenerate the catalogue and validate the same invariants.
[GOLEM equality result](../../benchmarks/results/fedot-graph-benchmark-planning/golem-catalogue-equality.json)

The Rust bounded optimizer already handles attempt accounting, result
reconciliation and stable fitness ranking. A caller mutation hook lets
it use the branching edit choices. The pinned GOLEM optimizer accepts a
native mutation callable and the budgeted sequential dispatcher pattern
already used by the pilot. Record the different survivor and reproduction
policies in the measured comparison.
[Reachability result](../../benchmarks/results/fedot-graph-benchmark-planning/catalogue-reachability.json) ·
[GOLEM mutation hook][mutation]

## Holdout decision

The pilot opened the test file after selecting one run's winner. This
benchmark freezes all 20 scheduled outcomes and the common starter in a
separate stage. Use separate test features and labels so file access
can be verified through refit, prediction and scoring. The pair summary
uses shared test-row resamples because all seeds evaluate the same holdout.

[operations]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/operations/operation.py#L85
[order]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/pipelines/node.py#L329
[merger]: https://github.com/aimclub/FEDOT/blob/d1875e7a1ba49c94d13c51d97ec78829bf459ca8/fedot/core/data/merge/data_merger.py#L111
[mutation]: https://github.com/aimclub/GOLEM/blob/2ee6d82b9e4846598020e39d5f052bef2669a7e7/golem/core/optimisers/genetic/operators/mutation.py#L130
