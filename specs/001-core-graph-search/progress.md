# Core graph search progress

## 2026-12-07

- Stage — standalone core search implemented, benchmarked and verified.
- Rust baseline — `83c8ded491d24876612ca9b810a88de3aa796887`.
- Original fixture reference — GOLEM 0.4.2, `ae07c3046c6d1c320382fb160b1be80429938f39`.
  The inspected FEDOT commit `d1875e7a` is on `refactor/fedot_1.0.0` and
  requires GOLEM 0.5.x. For the future consumer trial, pin a refactor snapshot
  and record the GOLEM release supported by that snapshot.
- Orchestration — the main session drafted the artifacts. One read-only Astra
  high reviewer checked the Python and downstream code in the specification
  stage. A separately approved read-only Astra high reviewer checked Rust
  callers, graph ownership, failure paths and the benchmark in the planning
  stage. See the [glossary](../../docs/GOLEM-GLOSSARY.md) and
  [research decisions](research.md) for source evidence.
- Verification — Spec Kit resolves this feature directory. On this host the
  default macOS 27 SDK failed to link Rust 1.85 dependencies. With the installed
  macOS 15.4 SDK, the workspace run reached the unit suite, with 156 passed,
  1 failed, and 17 ignored. The failing `test_minimal_valid_evals` then passed
  twice and failed once on three isolated runs. The failure was an
  `EvaluationAttemptsError` in the reproduction controller. The
  planning-stage rerun passed with 157 passed, 0 failed and 17 ignored.
- T001 — the isolated Python 3.10.18 environment at
  `/Users/lopatenko/Desktop/FEDOT/.venv` met all 23 active requirements
  declared by the Python reference. A fresh install from PyPI was blocked
  by sandbox DNS, so the existing environment was reused read-only.
  Setting `PYTHONPATH="$PWD/GOLEM"` imported `EvoGraphOptimizer` from the
  clean local 0.4.2 source. The sequential smoke run returned one valid
  winner after two evolutionary steps. The dependency list was captured
  in `benchmarks/results/core-python-environment.json`.
- T002 — the [shared fixture](../../benchmarks/001-core-graph-search/data/core_graph_search.json)
  has five starting graphs and three edits. The pinned GOLEM reference
  verified node parameters, shared-parent identity, edge direction, the
  two-root case, both deletion outcomes and every expected fitness.
  Best starting fitness was 1 and best fixed-trace fitness was 0.
- T003 and T004 — the focused suite first failed to compile because the
  public graph conversion was missing. With checked import and inspection
  in the library, all four new graph checks passed. The Cargo filter
  `dag` passed 38 tests, including the relevant existing DAG tests.
  Formatting and Clippy passed. The workspace run reported 160 passed,
  17 ignored and the same pre-existing `test_minimal_valid_evals`
  failure. That test passed on the immediate isolated rerun.
- T005–T008 — the new tests first failed to compile because the public
  bounded API was missing. With the API in place, the single-node
  fixture improved from fitness 1 to 0 over two evolutionary steps.
  Two runs with the same seed over five starting graphs produced
  identical histories. Tests also verified exact limits, caller rules,
  score reuse, and malformed, reordered and failed evaluations.
  The focused suite passed 14 tests in both debug and release builds.
  The workspace passed 171 tests with 17 ignored. Formatting and strict
  Clippy passed.
- T009–T011 — the comparisons use clean GOLEM 0.5.0 commit
  `2ee6d82b9e4846598020e39d5f052bef2669a7e7` with Python 3.10.18.
  The working source was isolated from both local GOLEM checkouts.
  All 30 fixed traces matched. All ten live seeds on both implementations
  reached fitness 0 with 80 successful evaluations per seed. The live
  comparator withheld a timing ratio because the search policies and
  counted work differ. Commands are in the [quickstart](quickstart.md)
  and results in the [benchmark README](../../benchmarks/README.md).
- T012 — the Rust workspace passed 171 tests with 17 ignored. Formatting
  and Clippy passed, including strict Clippy for the benchmark binary.
  The legacy benchmark entry points passed a smoke run. Using copies of
  the reports, the comparator rejected a different fixture, invalid
  accounting and a mismatched trace. It withheld the timing ratio for
  different host metadata. The glossary checksum matched the baseline.
- Next milestone — specify one real FEDOT pipeline search against
  a pinned 1.0.0 refactor snapshot.

The baseline test can be reproduced on this host with the installed SDK.

```sh
SDKROOT=/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk \
  cargo test --workspace --locked --offline
```

The local Python reference import can be repeated from the repository root.

```sh
PYTHONPATH="$PWD/GOLEM" /Users/lopatenko/Desktop/FEDOT/.venv/bin/python -B -c \
  'from inspect import getfile; from golem.version import __version__; from golem.core.optimisers.genetic.gp_optimizer import EvoGraphOptimizer; print(__version__, getfile(EvoGraphOptimizer))'
```

The Rust graph checks use the same local SDK as the baseline.

```sh
SDKROOT=/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk \
  cargo test -p irongolem-tests --test unit bounded_search --locked --offline
SDKROOT=/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk \
  cargo test -p irongolem-tests --test unit dag --locked --offline
```
