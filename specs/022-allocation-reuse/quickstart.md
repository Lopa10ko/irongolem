# Verify mutation buffers and child lookup

Check that repeated edits preserve child order and that scratch space never carries links from one attempt into the next.
Run the following checks from the workspace root.

```sh
cargo test --locked -p irongolem-tests --test unit graph_comparison
cargo test --locked -p irongolem-tests --test unit mutation::indexed
```

[Child lookup tests](../../irongolem-tests/tests/unit/dag/graph_comparison.rs) and [mutation tests](../../irongolem-tests/tests/unit/optimizers/gp_operators/mutation/indexed.rs) exercise the [requirements](spec.md).
