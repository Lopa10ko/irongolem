# Plan · 021

The main session owns [Spec 021](spec.md), implementation and verification
in the existing Specify 1.4.0 workspace. Use Rust 1.85 and the local tree
through 020 at base `48c83b4`. No dependency or public API changes.

1. Reproduce the final 020 build against its source and binary hashes.
   Test the old path through the public mutation operator and compare
   new candidates with `deep_clone` followed by the original single change.
   Check node and edge order, lookup of children, shared ancestors, fresh
   identities, random state, factory progression and verifier side effects.
2. Keep storage private to a mutation attempt. Index the active nodes by
   pointer and pack incoming edges in one array with per-node bounds.
   Verify a single root, full reachability and no back edge iteratively.
   Produce the same root-first depth-first order as the linked update.
   Use the old path before consuming random draws on unsupported inputs.
3. Reuse the same shuffled exchange selection. Build isolated links for
   the final candidate only. Source content for the replaced primary is
   unnecessary. For a replaced node with parents, 020 child lookup also
   exposes its displaced copy. Preserve that copy in the same position.
   Reserve child lists by degree. Keep fresh UIDs and all unchanged extras.
   A complete single-root DAG with unchanged adjacency satisfies all four
   built-in rules. Use this proof only for the known default verifier.
   Always run caller-provided checks, with no locks or cached state across
   callbacks. Preserve the final 020 comparison and other mutation paths.
4. Keep 019 instrumentation. Attribute index construction and private
   materialization to cloning, exchange choice to operation change and
   any explicit verifier call to verification. Compare their combined
   time and elapsed search time since the index also establishes validity.
   Run the [fixed comparison](spec.md) after the focused and workspace
   tests, CPU replay and live 24-search preflight. Use matching archived
   020 outputs as a correctness oracle and fresh 020 runs for timing.
5. Audit the unfiltered records, recheck earlier milestones, preserve the
   patch and hashes to reproduce the baseline, and document results and
   limits in [progress](progress.md) and [quickstart](quickstart.md).

The compact storage has O(nodes + edges) scratch space. A linked result
remains necessary because callers can mutate nodes directly or keep a
candidate after rejecting it. Reusing these nodes would break isolation.
The existing converted graph discards extra content. Reusing it for an
edit would lose data.
