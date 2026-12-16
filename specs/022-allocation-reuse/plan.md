# Plan · 022

The main session owns [Spec 022](spec.md), the implementation and all
verification in this checkout through 021 on `48c83b4`. Use the existing
Specify 1.4.0 setup, Rust 1.85, pinned GOLEM and unchanged search fixture.

1. Check all 021 source hashes and preserve the matching release. Use
   separate diagnostic builds in temporary copies. Replay the existing
   cold 512-individual, 16–18-node, eight-worker seed 1 case. Count Rust
   allocation requests by origin and size and sample live bytes after each
   recorded generation, search return, history release, optimizer release
   and cache release. Record which lifetime to target. Diagnostic runs
   have no timing or resident memory claim.
2. Keep reusable buffers local to one population call. Reset every index
   and traversal before reading mutable links. No thread-local pools in
   the library, locks across callbacks or references in retained scratch.
   Test smaller and larger inputs, invalid topology, retries, mutation
   parity and independent calls.
3. Reduce retained graph allocations identified in step 1. Preserve
   observable links, lookup order, edits, full histories and all 021 rules.
   Repeat the allocation diagnostic and compare with the original trace.
4. Test debug and release, Metal, profiling, earlier examples and pinned
   reference checks. Run CPU and Metal preflight. Alternate the builds
   on the [019 grid](../019-search-profile/spec.md) with the 021 seed
   and order schedule, enforcing the archived 021 trajectory per job.
5. Verify the archive independently, including malformed records. Preserve
   hashes and the reversible source delta. Check rebuilt binaries and
   document the results in [progress](progress.md) and [quickstart](quickstart.md).
