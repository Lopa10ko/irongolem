# Plan · 022

1. Check how mutation and graph construction retain nodes and parent links.
2. Keep reusable buffers local to one population call. Reset every index
   and traversal before reading mutable links. No thread-local pools in
   the library, locks across callbacks or references in retained scratch.
   Test smaller and larger inputs, invalid topology, retries, mutation
   parity and independent calls.
3. Reduce retained graph allocations identified in step 1. Preserve
   observable links, lookup order, edits, full histories and all 021 rules.
