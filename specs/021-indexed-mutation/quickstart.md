# Verify indexed mutation

Check the linked and indexed paths on shared ancestors, retry isolation, verifier edits and seeded choices.
Run the following checks from the workspace root.

```sh
cargo test --locked -p irongolem-tests --test unit mutation::indexed
```

[Mutation tests](../../irongolem-tests/tests/unit/optimizers/gp_operators/mutation/indexed.rs) exercise the [requirements](spec.md).
