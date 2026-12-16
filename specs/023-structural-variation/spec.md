# Spec 023 · Structural mutation and subtree crossover

## Goal

Measure whether reducing the work needed to edit private offspring makes
complete Rust searches faster and less memory intensive. Spec 022 measured
single changes with crossover disabled. Its existing timings cannot serve
as the control for insertion, deletion, edge addition or subtree exchange.

Keep the [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md), public graph API,
CPU default, evaluation semantics, history, survivor selection and archive.
Use GOLEM 0.5.0 at `2ee6d82b9e4846598020e39d5f052bef2669a7e7` as the
behavioral reference and [022](../022-allocation-reuse/spec.md) as the exact
Rust control. No training, holdout access or change to the search policy.

## Acceptance

| ID | Observable requirement |
| --- | --- |
| FR1 | Compare three workloads separately. Exercise insertion, deletion and edge addition without crossover, subtree crossover without mutation, and crossover followed by mutation. Count actual changes and distinguish rejected attempts and skipped pairs. |
| FR2 | Preserve RNG and factory call order, probability boundaries, retries, unchanged candidates, verifier calls and the two independent depth checks. Preserve the existing treatment of ancestors shared across branches. |
| FR3 | Preserve node order, ordered incoming links, child lookup order, root selection, node content, repeated links and equality. Neither successful edits nor failed attempts may change the parent or leak mutable nodes between offspring or retries. Preserve fitness and parent operators. |
| FR4 | Test both operators against 022 and the relevant GOLEM tests. Require matching ordered graphs, scores, evaluation work, history, lineage and archives before interpreting time or memory. |
| FR5 | Compare fresh releases with identical inputs and measurement boundaries. Report paired elapsed times and process peak resident memory by workload, with means, medians, regressions, raw records and reproducible builds. |

## Interpretation

Compare each workload against its own 022 control. Use the paired median
022 / 023 time ratio and median paired reduction in peak RSS. A ratio above
one indicates a speedup. A positive memory difference indicates savings.
Report the two outcomes independently, even if they disagree. Report
individual settings and large deep searches separately. Arithmetic graph
search measures framework costs and cannot establish training speed or F1.

## Agreed timing protocol

The [arithmetic evaluator](../../crates/irongolem/src/golem/optimisers/evaluation/metal/mod.rs)
requires a binary operation to have two inputs. Inserting or removing an
edge can change a unary operation to a binary one or the reverse. Rejecting
each such edit changes which offspring enter the population. Both releases
adapt operations only on evaluation copies and preserve the raw ordered graphs in the search, cache and history.

Run 864 cold-cache searches, including 144 warm-ups. Each
build runs the three workloads, populations 32, 128 and 512, starting
sizes 6–8 and 16–18, two and eight CPU workers and synchronous and
asynchronous Metal. Keep six generations, 16,384 samples, a batch limit
of 128, 16 groups per graph, a shared 1 MiB Metal buffer cap and five
measured paired seeds after one warm-up. Exclude only the preflight
and warm-ups. This is separate from the small Rust regression tests.

Use the 019 seeded arithmetic inputs, objectives, initial graphs,
steady-state inheritance, population and history rules. For active
operators set probability one, ten attempts and uniform selection
among the three structural mutations or subtree crossover alone.
Inactive operators use the explicit disabled variant and probability zero.
Admit a single-output DAG with up to 32 nodes, depth at most 18,
and at most two distinct inputs per operation. Keep the existing verifier.
Do not collapse duplicate requests within a restart.

On a private request copy, map add to identity and subtract to negate
when the operation has zero or one parent. When a unary operation gets
a second parent, map negate to subtract and identity or increment to add.
Keep already compatible operations, all edges and input order. Record
request and scoring digests separately. Include copying and adapting
inside the search timer on all four backends.

Preflight both releases on all four backends for each workload at 512
individuals, 16–18 initial nodes and seed 1. Require the same evaluation
and edit counts, raw and adapted requests, scores, lineage, generation
and archive traces. Abort on any discrepancy. Apply the same checks to
every job. Compare only matching seed, workload, population, length and
backend. Alternate the first release and rotate backend order. Each
process starts fresh. Time starts before optimizer construction and ends
after final choices. Peak RSS uses the process high-water mark through
that return, including setup. Report milliseconds and MiB.
