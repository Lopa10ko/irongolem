# Dataset and design decisions

## Fresh development folds and holdouts

Plan with the UCI three-class **Vertebral Column** subset and the UCI
**Waveform Version 1** archive. Repository benchmark records show prior work
on Wine recognition, Dry Bean, Steel Plates, Optical Digits, Human Activity
Recognition and student outcomes. The two selected archives supply a new
clinical task and a new generated-signal task. Dataset selection used source
structure and class coverage, before any model fitting. [Vertebral Column](https://doi.org/10.24432/C5K89B) · [Waveform Version 1](https://doi.org/10.24432/C5CS3C)

- In Vertebral Column, parse `column_3C.dat` in file order. Keep the first
  five measurements and omit the grade of spondylolisthesis, a measurement
  that directly describes one target diagnosis. Map disk hernia, normal
  and spondylolisthesis to 0, 1 and 2. The source describes one row per patient.
- In Waveform, decode `waveform.data.Z` from the official ZIP. Use the 21
  attributes and the final class field. The independent measurement unit is
  a generated waveform. Include the synthetic origin in the results report.

Anuran Calls had too few specimens to put each family in both the holdout
and every development fold. Two families had five specimens each, while
the protocol requires at least six independent groups per class. Vertebral
Column also has a modest test cohort. The paired bounds will reflect the
observed uncertainty, and any conclusion is specific to these two workloads.
[Anuran Calls source](https://doi.org/10.24432/C5CC9H)

### Reproduce the pinned row lists

1. Read the exact archive member and retain the zero-based record index in
   source order, ignoring empty lines. Verify the SHA-256 digests and feature
   and target dimensions in [sources.json](../../benchmarks/005-rust-search-policy/data/sources.json).
2. In each class, order rows by the SHA-256 digest of ASCII
   `{dataset}:holdout:42:{row}`, with source row index as the tie-breaker.
   Assign the first `(class_count + 2) // 5` rows to test.
3. In each class, order the other rows by the digest of
   `{dataset}:fold:43:{row}`, with the same tie-breaker. For the zero-based
   position `i` and integer class `c`, assign validation fold `(i + c) % 5`.
   Use the other four validation folds as that fold's fit rows.
4. Sort each list by source index. Store the existing compact JSON object
   with keys in sorted order, followed by one newline. Compare the bytes and
   digest against the [Vertebral pin](../../benchmarks/005-rust-search-policy/data/vertebral-folds.json) and
   [Waveform pin](../../benchmarks/005-rust-search-policy/data/waveform-folds.json).

The reduced feature vectors in each dataset are finite and unique.
All rows occur exactly once across test and five validation lists, and all
classes occur in the test split and in every fit and validation split.
Vertebral test class counts are 12, 20 and 30. Waveform test class counts
are 331, 329 and 339. Source labels were used to balance the partitions.
Search workers receive the development data; the held-out files are
materialized and isolated at benchmark preparation.

## Search policy

The previous CV runs established that repeated canonical IDs repeated the
same five fold outcomes. The existing graph catalogue already enumerates
the legal destinations by family. Its ordered adjacency permits an exact
eligibility check in Rust and consistent fallback when a population has no
available edits. Filtering known destinations before sampling eliminates
blind retries and their risk of stopping despite reachable graphs.
[Prior benchmark](../004-cv-winner-selection/progress.md) · [Catalogue](../../benchmarks/fedot_pilot/graph_catalogue.py)

Reusing evaluated scores for duplicate individuals would save fits.
The accepted experiment instead measures a policy that submits new legal
offspring under the same fit count. Broader coverage is the immediate check.
Held-out differences decide whether the selected graphs improve.
