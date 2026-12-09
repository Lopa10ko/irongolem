# Fixed-time benchmark contract

## Entry points

- Register the data pins with `cv_benchmark.py prepare`. Use the
  existing `--source-dir`, `--pins`, `--suite` and `--rust-binary`
  arguments. Materialize a fresh timed suite, policy and split
  manifests. Prepare the pinned branching catalogue before timing.
- Use the existing Rust `--verify-cv-batch` and Python `verify-parity`
  paths on both prepared development partitions. Persist aligned
  parity and starter records before enabling timed runs.
- `timed.py run --suite DIR --pins DIR --dataset ID --driver rust|golem
  --seed N --rust-binary PATH --fedot-root PATH --golem-root PATH` launches
  one pinned driver under the external supervisor. Use the pinned
  Python interpreter to run it. The fixed-time mode uses an internal
  driver flag and forwards the same monotonic origin and deadline.
- `timed.py audit --suite DIR --pins DIR --through 1` independently
  replays both seed 1 pairs before opening the remaining schedule.
  Use `--through 10` for the full run and overlap audit.
- The existing `cv_benchmark.py freeze`, `score` and `compare` commands
  select timed behavior from the source and suite pins. Reject any
  attempt to mix run profiles. Score accepts the sealed test root
  and pinned FEDOT and GOLEM checkouts.

## Time and evidence

The runner computes a deadline of `origin_ns + 60_000_000_000` before
launch and checks the process independently of the drivers. Require
`admission_ns < deadline_ns` and `completion_ns <= deadline_ns`.
A completion record refers to a validated verdict and its full five-fold
payload. Verify sequence, payload digest, timestamp and fold provenance
before replay. Record a late result as diagnostic evidence only.

The supervisor writes one terminal record from the preserved events,
including for startup failure, deadline and early exhaustion. It
records the signal times, exit cause and cleanup duration. Unreconciled
events or deadline violations invalidate the timed record and remain
visible in the schedule. A short prefix with no other violation is a
valid timed record. A run without a valid completion has no winner.

Count admitted individuals, valid on-time completions and distinct graph
IDs separately. Count repeats only when a fresh evaluation completes.
Report reused scores according to each driver's recorded reuse boundary,
and track rejected, partial, failed, late, confirmed and unknown counts.
Replay best CV F1 and distinct row-aligned OOF vectors at each checkpoint.
Pick earliest submission order within an exact best-F1 tie.

## Suite freeze and test quality

Require the twenty times-and-policy-matched terminal records on each
dataset and receipts for both independent starter choices. Freeze the
whole suite before opening either feature file. A change to the contents
or fingerprints of the suite, partitions, events, outcomes or selection
blocks test access. Persist terminal refits on both datasets before
either feature read. Save predictions on both datasets before either
label read. Keep original choices through failed refits or scoring.

Report the paired total and distinct completion differences, their means
and medians, and the Rust minus GOLEM, Rust minus starter and GOLEM minus
starter weighted F1 differences. Compare valid zero-work pairs for
throughput even if the F1 difference is unavailable. Use 10,000 bootstraps
with seed 104729 and common paired-seed and held-out row draws within
classes for both workloads. Use the linear percentiles at
`0.05 / (2 * 6)` and `1 - 0.05 / (2 * 6)`. Reliability requires
complete ten-pair cohorts and the specified direction on both datasets.
