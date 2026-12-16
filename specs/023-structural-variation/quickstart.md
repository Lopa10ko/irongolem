# Verify structural mutation and crossover

Check ordered graphs, parent isolation, retries, depth limits and lineage for mutation, crossover and their combination.
Run the following checks from the workspace root.

```sh
cargo test --locked -p irongolem-tests --test unit structural_variation
```

[Structural variation tests](../../irongolem-tests/tests/unit/optimizers/gp_operators/structural_variation.rs) exercise the [requirements](spec.md).
