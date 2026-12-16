# Spec 019 · Complete evolutionary search profiles

## Question

[018](../018-async-evaluation/progress.md) measured eight consecutive batches.
Does asynchronous Metal still reduce elapsed time once the optimizer has
to generate graphs, select survivors, maintain a Pareto archive and record
history? Profile the complete Rust search and recommend where to optimize
next. Keep CPU as the default. No search policy or kernel changes.

## User scenarios and acceptance

| ID | Observable requirement |
| --- | --- |
| FR1 | Replay the same seeded six-generation search with CPU pools of two and eight workers and synchronous and asynchronous Metal at 16 groups. Time construction of the initial population and optimizer through the returned archive. Report setup and prior cache preparation separately. |
| FR2 | Cross populations of 32, 128 and 512 with short and deep branching graphs and cold, partial and full cache priming. Use real prior restarts. Report measured requests, submitted, failed, inherited, hit counts, hit rates and returned quality. |
| FR3 | Require actual ordered survivor, lineage and archive parity with the CPU control, the same scores, successful work and stopping point. Verify the live device, a two-slot path and a full cache with no GPU calls before the matrix. Stop on mismatch. |
| FR4 | Profile non-overlapping elapsed times for evaluation, offspring generation, survival and recording. Split evaluation into backend calls and host work. Report per-process peak resident memory, live heap at search boundaries and separately capped explicit Metal data buffers. Avoid counting concurrent intervals twice. |
| FR5 | One warm-up and five paired measured seeds per setting and arm. Preserve raw runs, validation records, configuration and source hashes. Report paired wins, mean and median times, memory and uncertainty. Rank follow-up work by measured cost. |
| FR6 | Preserve the [glossary](../../docs/GOLEM-GLOSSARY.md), earlier behavior, CPU controls, 1 MiB Metal budget, and holdout seals. Use the existing optimizer. Check the Rust workspace, release build, Clippy, formatting and archived results. |

## Fixed comparison

Use 16,384 deterministic f32 samples, 128 graphs per dispatch, the same
score vector (loss, node count), single-operation mutation, steady-state
SPEA2 selection and full history. Keep setup, verification, output and
cache priming outside the search timer. Report actual hit rates. Do not
infer a speedup from raw evaluation throughput or from setup alone.
With a fully primed cache, backend comparisons measure host noise.

Use one fresh process per arm, seed and setting. Rotate order within
pairs. Require a lower median full-search time than the faster CPU pool
and wins over both pools in at least four of five paired seeds to call
a local GPU benefit. Require at least one device submission and check
the same rule against synchronous Metal for an asynchronous benefit.
Report all settings regardless of direction. These are descriptive
thresholds for this machine. Do not extrapolate to FEDOT training.

The search reference is [014](../014-native-multi-objective/spec.md)
and GOLEM 0.5.0 at `2ee6d82b9e4846598020e39d5f052bef2669a7e7`.
The GPU controls are [017](../017-metal-kernel-optimization/spec.md)
and [018](../018-async-evaluation/spec.md).
