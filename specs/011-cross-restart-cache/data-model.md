# Data model

## Window inputs

A trial is identified by the pinned dataset, arm and trial number. A
restart adds the seed, restart number and 60-second grant. The cache-enabled
arm binds any earlier valid terminal records from the same trial using
`{path, sha256, restart}`. The first restart and current Rust arm have an
empty list. The Rust process opens those predecessor records under its
own time grant.

## Evaluation evidence

A hit records `cache_source = {restart, id, payload_sha256}` identifying
one fresh, successful earlier evaluation for the same graph. The current
individual keeps its own ID, graph lineage and timestamps. Its result has
the same fold labels, row fingerprints, fold scores and pooled fitness as
the source, with zero charged fit slots, zero fit timers and no worker
admissions. The audit verifies the result against the bound predecessor
and counts worker fold events to measure physical work.

## Freeze receipts

The search receipt binds all 20 terminal windows. The shortlist receipt
binds one ordered list for each dataset and arm. Each confirmation binds
its specific list and authenticates all four shortlist records before
reserve access. The selection receipt binds the two starters and four
decisions. Reserve labels and predictions recorded by the confirmation
worker are sufficient to reproduce reserve F1. Holdout features and
labels have no role after preparation.
