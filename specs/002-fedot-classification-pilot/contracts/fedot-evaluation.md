# Rust–FEDOT evaluation contract

## Run the pilot

The `fedot_pilot` binary in the `irongolem-bench` package accepts an explicit
Python interpreter, FEDOT and GOLEM checkout paths, a search seed, and an
output path. The Python baseline accepts the same paths, seed and output path
through the selected interpreter. The [quickstart](../quickstart.md) shows
both commands. Each run checks the exact source revisions and imported module
paths before submitting an individual. Failure to start or verify the
evaluator is recorded with zero attempts.

## Send and receive

Use one UTF-8 JSON object per line. Each line is at most 1 MiB. Rust allows
120 seconds for startup and 30 seconds for a batch or final refit.
These are evaluator deadlines shared by all Rust seeds. The GOLEM baseline
evaluates in-process and records that difference in its manifest. The child
uses stdout for protocol messages and stderr for diagnostics. One request
can be outstanding at a time. The fit and score routine takes the same inputs
in both search drivers.

| Message | Direction | Required fields |
| --- | --- | --- |
| `ready` | Python → Rust | `version: 1`, Python dependencies and actual import paths and revisions, dataset fingerprint and split row IDs, CPU settings |
| `evaluate` | Rust → Python | Monotonic integer `request_id`, ordered `individuals` with integer `id` and `graph`. The fixed-batch check also requests `capture_graph`. |
| `evaluated` | Python → Rust | Matching `request_id`, Python batch time, and `results` addressed by individual ID |
| `refit_selected` | Rust → Python | Monotonic `request_id`, winning `id` and `graph` |
| `refit_result` | Python → Rust | Matching `request_id` and winning `id`, either held-out predictions, `test_f1` in `[0, 1]` and phase timings or a staged failure |
| `error` | Python → Rust | Fatal startup or request processing error with a plain-text `message` |

Every sent graph uses `ConvertedGraph` with `nodes` and `edges`. Every node
has a string `name` and object `params`. Every edge has two zero-based indices,
`[parent, child]`. Rust checks the DAG and allowed shape before submission.
For a well-formed submitted graph, Python restores the pipeline and runs FEDOT
classification verification before fitting. The worker also enforces the
pilot shape and operation catalogue. This preserves FEDOT's validation failure
for a preprocessor root when testing the lower-level evaluator boundary.

An evaluation success includes `id`, a finite `fitness` in `[-1, 0]`, a list
of validation `predictions` as `{row_id, label}` pairs, and per-stage telemetry.
A failure includes `id`, an `error` with a `stage` and `message`, and available
telemetry. Stages are `validation`, `fit`, `score` and `exchange`. Always
include whether fitting started, using null when an interruption makes it
unknown. Final refit has its own outcome and cannot change search fitness.
Search requests cannot select input rows or ask for test predictions. A
worker accepts one final refit request after completing search requests.
With `capture_graph` set, the reply includes the restored operation names,
supplied parameters and edge so the fixed-batch check can inspect conversion.

## Reconcile a batch

- The attempt counter increments by the dispatched batch size before sending.
  The current remaining evaluation budget limits the size.
- Reply order is arbitrary. A missing, duplicate or invalid result fails
  that submitted ID. An unsolicited ID is logged and discarded. A result
  with no readable ID is a malformed envelope.
- Invalid envelopes, mismatched request IDs or message kinds, frame size
  violations, timeouts, EOF, and a lost pipe stop search. Charge each
  outstanding ID once as a failure, keep earlier results, and report
  `evaluator_interrupted` with a cause. An interrupted final refit is reported
  as a final refit failure. Use no retries.
- The Rust driver owns the child. Perform blocking pipe I/O off the search
  thread and close or terminate and reap the child on each terminal path.
  Preserve the history and any completed replies when the child fails.

See [data and run record](../data-model.md) for seed, row ID and timing rules.
