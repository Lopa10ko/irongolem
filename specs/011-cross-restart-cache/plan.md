# Implementation Plan: Share Rust CV evaluations across restarts

[Specification](spec.md) · [Tasks](tasks.md) · [Acceptance commands](quickstart.md) ·
[Data model](data-model.md) · [Research evidence](research.md)

## Summary

Extend the timed FEDOT pilot and reuse its normal Rust evaluation callback.
The cached arm loads validated result records from earlier windows in the same
trial while its own clock runs. The control follows the existing Rust path.
Compare both arms with one paired 330-second trial on each pinned dataset.

## Technical Context

- Rust edition and offline lockfile follow the workspace. No new dependencies.
- The pinned fitter/evaluator are FEDOT `d1875e7a1ba49c94d13c51d97ec78829bf459ca8`
  and GOLEM `2ee6d82b9e4846598020e39d5f052bef2669a7e7` with the Spec 010
  runtime, catalogue, one worker and one model thread.
- Each arm gets five new optimizers and cutoff-supervised processes. Alternate
  order across datasets. Keep the starter and up to three diversity-aware
  finalists in a separately timed 30-second confirmation per arm.
- Use the existing finalist suite and its receipt format. Isolate the profile
  under `cross_restart_cache` and preserve earlier profile entry points.
  Both reserve and holdout roots remain outside the suite.

## Constitution Check

The experiment changes the timed pilot only. The library graph and optimizer
remain independent of FEDOT. The Rust callback resolves hits and the normal
worker handles misses. The paired control differs only in the use of earlier
evaluation results. Acceptance uses the glossary, exact workload pins and
normal CLI with saved replayable evidence.

## Structure and execution

1. Pin two official archives, encodings and group-aware assignments as
   verifiable source leaves. Stage the development data and reserve separately
   from the sealed holdout.
2. Before a cached restart, bind the preceding valid terminal records to the
   window inputs by hash. Rust loads them under the cutoff, checks the workload
   and indexes only an earlier fresh, valid, complete evaluation by graph ID.
3. Journal a hit with the earlier restart, individual ID and source payload
   hash. Retain the exact folds and fitness. Reset physical fit data and log
   the current admission, lookup time and completion. Validate the reference,
   exact payload and absence of worker work in Python replay.
4. Bind the independent arm shortlists, results and starters through the
   common finalist stages. Disable holdout operations before resolving their
   paths. Produce a read-only reserve report from the authenticated freeze.
5. Verify the cutoff fixtures and live parity first. Run the two paired
   trials serially, freeze all four shortlists and run the four confirmations.
   Replay cached evaluations and actual fits before comparing scores.

## Hypothesis and interpretation

Cross-restart reuse should increase distinct CV predictions at the same
elapsed time while preserving reserve F1. Repeated predictions and graph
evaluations are counted separately. Reserve scores select winners and support
a development comparison. The protocol stops with sealed holdouts.
