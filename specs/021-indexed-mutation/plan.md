# Plan · 021

1. Test the old path through the public mutation operator and compare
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

The compact storage has O(nodes + edges) scratch space. A linked result
remains necessary because callers can mutate nodes directly or keep a
candidate after rejecting it. Reusing these nodes would break isolation.
The existing converted graph discards extra content. Reusing it for an
edit would lose data.
