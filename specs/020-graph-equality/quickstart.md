# Verify graph equality

Compare root sets and parent multiplicities against the description rule, then check live edits and skipped crossover pairs.
Run the following checks from the workspace root.

```sh
cargo test --locked -p irongolem-tests --test unit graph_comparison
cargo test --locked -p irongolem-tests --test unit gp_operators::crossover
```

[Graph comparison tests](../../irongolem-tests/tests/unit/dag/graph_comparison.rs) exercise the [requirements](spec.md).
