# Research decisions for blocked promotions

[Specification](spec.md) · [Source index](../../benchmarks/010-blocked-promotions/data/sources.json)

## Fresh datasets with existing holdout boundaries

MovementAAL uses four rows per recorded trajectory. Split each trace
into four contiguous nonoverlapping windows and compute four means and
four ranges from the four RSS anchors. Convert exact rational summaries
to binary64 once. Group all windows from one trajectory. Preserve the
authors' external environment 3 as the sealed holdout. Within environments
1 and 2, hash-rank trajectories in each environment and class stratum,
reserve the first fifth rounded down, and assign the rest round-robin
to five folds. Counts describe scored windows and trajectory groups.
The archive identifies trajectories and environments, so the benchmark
makes its grouping claim at trajectory level.
[UCI source](https://archive.ics.uci.edu/dataset/348/indoor%2Buser%2Bmovement%2Bprediction%2Bfrom%2Brss%2Bdata) ·
[Authors' protocol](https://arpi.unipi.it/handle/11568/237959) ·
[Encoding and group pins](../../benchmarks/010-blocked-promotions/data/uci-movement-aal-source.json) ·
[Exact row assignments](../../benchmarks/010-blocked-promotions/data/uci-movement-aal-splits.json)

UJI Pen Characters v2 uses the complete ten-digit block from all 60
writers and both writing sessions. Each row has ten within-sample
stroke and coordinate summaries. Normalize coordinate units using
the publisher's site-specific resolution and group by writer.
Preserve all 20 publisher test writers as the sealed holdout. Within
each site, hash-rank the publisher training writers and use the pinned
site quotas for the reserve and five search folds. Site and session
metadata serve the encoding and partition rules. The predictor vector
itself contains stroke and coordinate summaries.
[UCI source](https://archive.ics.uci.edu/dataset/177/uji%2Bpen%2Bcharacters%2Bversion%2B2) ·
[Encoding and group pins](../../benchmarks/010-blocked-promotions/data/uci-uji-pen-characters-v2-source.json) ·
[Exact row assignments](../../benchmarks/010-blocked-promotions/data/uci-uji-pen-characters-v2-splits.json)

Character Trajectories was considered for handwriting. Its recordings
come from one writer, while Pen Characters provides writer IDs and an
official unseen-writer split. Both chosen sources are fresh to the
repository's benchmark suite. The retained MovementAAL environment
boundary needs no reshuffling. Both workloads have similar row counts
to 009. The two cold four-fit rehearsals will check their actual fit
cost before measured work.
[Character Trajectories source](https://archive.ics.uci.edu/dataset/175/character%2Btrajectories) ·
[009 workload](../009-cv-quality-gate/plan.md#phase-0-reconstruct-the-frozen-datasets)

## Reproduce the pins

Independent parsers reconstructed both archives, the consumed member
hashes, row lineage, encoded predictors with target and group IDs, and
byte-for-byte split manifests. They checked class coverage in the
training complement and the validation portion of every fold. Neither
encoded dataset contains exact predictor duplicates. Preparation still
checks components joined by duplicate vectors, verifies the original
holdout boundaries and rejects mismatched pins.

| Pin | MovementAAL SHA-256 | UJI digits SHA-256 |
| --- | --- | --- |
| Download | `c657ee8635275145b11c9e4ed3b4647b876f8acb638e61e7b1a6a18f27e0472a` | `0881b522911b99d9922820289441b50fd3d307f71cd7f9cc70e86872424a5f90` |
| Source manifest | `c37481c93c34c4dc25707334e94a5e8a6635c5805f180579fa64a0c2c4952ccf` | `4f971ed53f9879a49972a6cadf44c852bb8a2b66a163d039146c8dad709a8194` |
| Split manifest | `1189784a1dd335a2faa483ae50faacb871a744febdb3bfeaa44de4bb87ff655d` | `9ddd60f0f0c5da3d0ebe2449e802dec1ace88fd2cd3e127984283d3c16cb027a` |

The source index SHA-256 is
`d09f3d9455b3d4dae290432ab709f50b3878cec0638e698abfa5ae276cb85cd1`.
The leaves specify the raw-to-row lineage, hash serialization and
split rules. The split files enumerate each role and fold. Hash and
class-count verification used source bytes and assignments only.
[Source index](../../benchmarks/010-blocked-promotions/data/sources.json)

## Fixed comparison and stop point

Reuse the 009 search settings, diversity shortlist, 0.010 criterion and
reserve selectors. Widening the diversity pool changes how many
below-margin graphs can use the existing slots. One-slot substitution
changes at most one graph and preserves the other finalists. Both
selectors see the final ordered shortlist and the same reserve scores.

Report observed blocks and descriptive paired reserve F1. Reserve F1
governs selection in both rules, so the experiment ends with a selection
receipt and a development report. Savings or losses on fresh holdouts
remain unmeasured. Keep both holdouts sealed even when no blocks occur.
Archived motivation (`benchmarks/results/fedot-cv-quality-gate/cv-margin-audit.md`)
