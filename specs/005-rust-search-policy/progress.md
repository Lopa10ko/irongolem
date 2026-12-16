# Rust search policy progress

**Revision** `feat/port-golem-optimiser` at `83c8ded` plus the current working tree.

**Implemented** An opt-in Rust bounded policy indexes the existing graph
catalogue and reserves canonical graph indices at batch construction.
It reuses the bounded evaluation and inheritance loops and falls back
to earlier scored parents. The CV loader verifies both data pin sets
and binds the distinct suite to its release binary. The native GOLEM
search policy stays pinned.

**Verified before search** Both dataset preparation paths passed data
tests. The 19 bounded-search and 7 benchmark binary tests passed.
Strict Clippy passed for the core, test support and benchmark crates.
The serial workspace suite passed 183 tests with 17 pre-existing tests
ignored. The new CV CLI rejects a different release binary before fitting.

**Live parity** Vertebral Column and Waveform passed five-fold parity
against direct FEDOT. The checks compared exact row-aligned labels,
root matrix digests and pooled F1, covered row faults and failed folds,
and confirmed both drivers agreed on the six starters. Both holdouts
were staged separately before either parity check.

**Run evidence** The seed 1 gate uses the same policy and source pins as
the full suite. Parity and measured records are in the [benchmark
directory](../../benchmarks/results/fedot-rust-search-policy/).

**Seed 1 gate** Both pairs had 300 charged slots, 300 confirmed root
fits and zero unknown fits per driver. Rust dispatched 60 distinct
graphs on each dataset. GOLEM dispatched 35 on each. Recomputed pooled
F1 and lineage were checked on the development folds before launching
seeds 2–10. [Seed 1 audit](../../benchmarks/results/fedot-rust-search-policy/checks/seed1-independent-run-audit.json)

**Suite fixtures** All 15 freeze and reporting tests passed, including
policy and binary tampering, malformed lineage, holdout phase ordering,
and positive, negative, tied and incomplete paired results.

## Matched search results

All 40 scheduled searches finished. Each charged and confirmed exactly
300 root fits, with zero unknown fits and zero failed evaluations. Rust
submitted 60 distinct graphs in every run. GOLEM averaged 36.6 per
dataset at the same fit count. Independent pooled development F1
agreed with all reported scores within `2.23e-16`.

| Dataset | Rust mean search time | GOLEM mean search time | Rust distinct graphs | GOLEM distinct graphs |
| --- | ---: | ---: | ---: | ---: |
| Vertebral Column | 5.89 s | 10.16 s | 60.0 | 36.6 |
| Waveform Version 1 | 22.34 s | 30.17 s | 60.0 | 36.6 |

These durations describe search with the configured drivers at equal root
fit counts. [Independent search audit](../../benchmarks/results/fedot-rust-search-policy/checks/all-independent-run-audit.json)

## Sealed holdouts and reliability

All 40 winners and both best starters were frozen under receipt
`c75f2541239cacdf1adec936dac68f608f8a33a968e2f80af754ebe81f82a0ac`.
The scorer's first launch stopped at the thread-count check before any
refit or holdout access. Receipt revalidation had loaded NumPy before
the evaluator set thread counts. The scorer now limits already-loaded
libraries to one thread, and the fixture tests exercise that case. The
retry used the same receipt and produced eight Vertebral refits and one
Waveform refit. Both refit records preceded either feature read, and both
prediction records preceded either label read.

| Dataset | Rust minus GOLEM mean F1 | Adjusted lower bound | Rust minus starter mean F1 | Adjusted lower bound |
| --- | ---: | ---: | ---: | ---: |
| Vertebral Column | −0.003582 | −0.029254 | 0.000000 | 0.000000 |
| Waveform Version 1 | 0.000000 | 0.000000 | 0.000000 | 0.000000 |

All ten pairs were eligible on both datasets. The prespecified reliability
test found no gain over either reference. On Vertebral Column, Rust tied
the best starter in all ten pairs and trailed GOLEM in three. On Waveform,
both drivers selected the same best starter in every run. Independently
rescored test F1 values agreed within `1.12e-16`, and the four adjusted lower
bounds agreed with the report.

[Full comparison](../../benchmarks/results/fedot-rust-search-policy/comparison.md) ·
[Frozen selection](../../benchmarks/results/fedot-rust-search-policy/selection.json) ·
[Independent test audit](../../benchmarks/results/fedot-rust-search-policy/independent-test-audit.json)

## Final checks

All acceptance tasks are complete. Formatting, strict Clippy, the serial
workspace Rust suite and the targeted Python suites passed. Rust checks
used the installed macOS 15.4 SDK because the default SDK's TAPI stubs
were incompatible with the local linker. The workspace passed 183 tests
with 17 pre-existing tests ignored. The live base and evaluator source
checkouts remained clean at their pinned revisions.

Self-review 95/100. The review caught scorer thread initialization during
receipt replay and added regression coverage. The results apply to the
two frozen CPU workloads.
