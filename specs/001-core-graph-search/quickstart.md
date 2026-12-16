# Validation and benchmark quickstart

The commands below verify the bounded search and compare it with pinned
Python GOLEM.

## Prerequisites

- Read the [GOLEM glossary](../../docs/GOLEM-GLOSSARY.md).
- Use Rust 1.85.0 and a clean checkout of GOLEM 0.5.0 at
  `2ee6d82b9e4846598020e39d5f052bef2669a7e7`. The shared fixture records
  its original GOLEM 0.4.2 source revision separately.
- Use a Python 3.10 virtual environment with the pinned checkout's
  `requirements.txt`. The Python runner selects the checkout via
  `--golem-root` and records the interpreter and resolved packages.

## Public contract tests

```sh
cargo test -p irongolem-tests --test unit bounded_search
cargo fmt --all --check
cargo clippy -p irongolem -p test-support --all-targets -- -D warnings
cargo test --workspace --locked
```

The focused suite must select the known winner, preserve shared parents
and return the same normalized history for repeated seeded runs. It must
also exercise invalid graphs, evaluation-result matching, budget limits,
and a failed run with no best individual.

On the inspected macOS host the default SDK could not link the project
with Rust 1.85.0. Prefix the Cargo commands with
`SDKROOT=/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk` if
the same SDK error occurs and that SDK is installed. See the
[progress record](progress.md) for the legacy reproduction-test baseline.

## Fixed candidate trace

```sh
irongolem_bench_dir=$(mktemp -d)
irongolem_golem="$irongolem_bench_dir/GOLEM"
git clone https://github.com/aimclub/GOLEM.git "$irongolem_golem"
git -C "$irongolem_golem" checkout --detach 2ee6d82b9e4846598020e39d5f052bef2669a7e7
python3.10 -m venv "$irongolem_bench_dir/venv"
irongolem_python="$irongolem_bench_dir/venv/bin/python"
"$irongolem_python" -m pip install -r "$irongolem_golem/requirements.txt"
cargo build -p irongolem-bench --release --locked
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 "$irongolem_python" -B benchmarks/bench_custom.py \
  --golem-root "$irongolem_golem" --mode core-trace --trials 30
target/release/bench_custom --mode core-trace --trials 30
target/release/bench_custom --compare \
  benchmarks/results/core-trace-python.json benchmarks/results/core-trace-rust.json
```

The shared fixture is `benchmarks/001-core-graph-search/data/core_graph_search.json`.
Compare node content, parent-to-child edges, objective values and the
predeclared best result. Checks for specified differences use their
individual expected outcomes. Keep timings for the fixed work separate
from the live search and record what the timed section includes.

## Repeated live search

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 "$irongolem_python" -B benchmarks/bench_custom.py \
  --golem-root "$irongolem_golem" --mode core-search --trials 10 --seed-start 1 --pop-size 5 \
  --generations 15 --max-evaluations 80 --n-jobs 1
target/release/bench_custom \
  --mode core-search --trials 10 --seed-start 1 --pop-size 5 \
  --generations 15 --max-evaluations 80 --n-jobs 1
target/release/bench_custom --compare \
  benchmarks/results/core-search-python.json benchmarks/results/core-search-rust.json
```

Start both from the same five graphs and use the same operation catalogue,
graph rules, integer objective and limits. Retain every raw run and report
the host, configuration, per-seed wall time, evaluation counts, best
fitness, stop reason and elapsed time spent in the evaluator. Separate
initial evaluation, evolutionary steps and final history recording when
checking the budgets. Report differences in policy or actual work alongside
the measurements.

## Result files

Both runners use schema `irongolem.bench.core.v1` for the two new modes.
The top level records `mode`, `implementation`, `environment`, `config`
and `trials`. The environment records the revision and working-tree status,
host and toolchain. The configuration records the fixture fingerprint,
limits and effective operator policy. Live trials record the seed,
attempted, successful, failed and reused evaluations, counted evolution
steps, best fitness, stopping reason, wall time and evaluator time.
Trace trials also contain normalized observed outputs for comparison with
the fixture expectations.

Compare reports with the same mode and fixture fingerprint. Check the
configured and observed work before interpreting a timing ratio. When
the live policies differ, label the result as a comparison of the two
configured searches.
