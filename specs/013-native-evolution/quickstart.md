# Verify native population evolution

Run from the workspace root with the pinned Rust toolchain.

```sh
cargo run --locked -p irongolem --example native_search
cargo test --locked -p irongolem-tests --test unit optimizers -- --test-threads=1
cargo test --locked -p irongolem-tests --test unit deep_clone_preserves
cargo test --locked --release -p irongolem-tests --test unit optimizers -- --test-threads=1
cargo test --locked --workspace -- --test-threads=1
cargo fmt --all -- --check
cargo clippy --locked -p irongolem -p test-support -p irongolem-bench --all-targets -- -D warnings
```

Check one initial graph, a five-individual extension, three evolution
steps and the final choice in the example. For a seeded replay, repeat
the two focused cases in separate processes with the same compiler and
lockfile. The test compares complete ordered graph sequences in memory.
Compare the printed hash between processes on the same build. The hash
excludes the fresh individual UIDs.

```sh
for i in $(seq 1 20); do
  cargo test --locked -q -p irongolem-tests --test unit -- \
    test_minimal_valid_evals seeded_reproduction_preserves --test-threads=1 --nocapture || exit 1
done
```

Set `golem` to the clean Python 0.5.0 checkout pinned in the
[specification](spec.md). Run the corresponding reference cases using
the isolated Python environment.

```sh
tests="$golem/test/unit/optimizers"
PYTHONPATH="$golem" "$python" -B -m pytest -p no:cacheprovider -q \
  "$tests/test_generation_count.py" "$tests/gp_operators/test_elitism.py" \
  "$tests/gp_operators/test_crossover.py" "$tests/gp_operators/test_selection.py" \
  "$tests/gp_operators/test_reproduction_controller.py"
```
