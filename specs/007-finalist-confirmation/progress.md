# Finalist confirmation benchmark progress

The integrated implementation extends the existing timed FEDOT pilot.
Rust and native GOLEM retain their search policies. The harness pins
the split, code, release binary, schedule and host before measured work.
See the [plan](plan.md) and [tasks](tasks.md).

## Preflight

- Both pinned archives regenerate the split files byte for byte. The
  007 data fixtures and the 004–006 CV and branching data checks passed.
- The Rust pilot passed 10 tests. The timing fixtures passed 14 tests.
  The native GOLEM driver passed 13 fixtures. Strict scoped Clippy and
  formatting passed. The scorer passed its three new fixtures and the
  20 earlier CV freeze and report fixtures.
- The integrated schedule and shortlist tests passed. They exercise
  the 300 search identities, the fifth-window checkpoint, exact
  prediction-vector deduplication, ties, the cutoff and CV fallback.
- Both real drivers passed the 60- and 90-second process cutoffs. The
  longest release took 7.5 ms across those four fixtures. The resistant
  descendant was released in 262.2 ms. The blocked 30-second
  confirmation was released in 6.7 ms and kept its CV fallback.
- Cold confirmation rehearsal on separate synthetic inputs fit and
  scored four graphs in 17.6 s for CMC's workload shape and 15.9 s
  for Deterding's. The first rehearsal fixture generated two identical
  vectors. The corrected fixture exercises all three challenger slots.

Acceptance logs and receipts (`benchmarks/results/fedot-finalist-confirmation/checks/`)

## Integrated launch

The first trial launch stopped before the first timed window. The
launcher was reading a derived split fingerprint from the raw split
JSON. It now obtains that fingerprint through `FrozenSplit`. The
regression fixture compares the launch fingerprint with the split
bytes. The suite was prepared again from the same source pins and
live parity was repeated before timed work.

Both repeated parity checks passed on all five search folds. They
verify row IDs, labels, root feature-matrix digests and pooled weighted
F1, including live agreement on the six starters. Reserved development
and test inputs are in external sealed roots.

## Trial 1 search gate

All 30 first-trial search windows reached terminal records with valid
timing. Both datasets passed direct replay of the five assigned seeds
per arm, the rotated order, cleanup, the 60-second prefixes of the
90-second controls, completed and distinct counts, and pooled CV F1.
The standalone search audit then independently reproduced the results.
The remaining 270 searches launched under the same pins. The reserved
development and holdout files stay behind their phase gates.
Trial 1 independent audit (`benchmarks/results/fedot-finalist-confirmation/checks/search-independent-through-1.json`)

## Full search and shortlist freeze

All 300 scheduled windows passed independent replay. All timing
records were valid, and cleanup took at most 32.4 ms. Independent
weighted F1 agreed with the search-fold records within `1.67e-16`.
The global shortlist receipt binds all 20 shortlist outcomes and
precedes any reserve access. Its SHA-256 is
`5b96fa6a8247d94d3a5fa7608240e4df53dcc804bc041a6e8ca3a4a7a6d77867`.

Both trial 1 confirmations fit and scored all four shortlisted graphs.
With shortlist preparation included, they used 16.8 s for CMC and
14.7 s for Deterding. Their independent journal replay passed before
the remaining confirmations ran.
Search audit (`benchmarks/results/fedot-finalist-confirmation/checks/search-independent-through-10.json`) ·
Confirmation gate (`benchmarks/results/fedot-finalist-confirmation/checks/confirmation-through-1.json`)

## Full confirmation and holdout scoring

All 20 confirmation windows completed four evaluations each. The longest
used 16.83 seconds of its 30-second allowance, including shortlist time
and process release. There were 80 FEDOT root fits, 335 node fits and
zero fallbacks. Across the 300 search windows, 103,246 evaluations were
admitted and 102,988 completed on time. The one late result was excluded
from selection.

The final receipt froze all 60 policy-trial outcomes, the 20 provisional
CV choices and both best starters at 21:09:04.776 MSK. The first holdout
feature read followed both refit records at 21:09:33.978 MSK. Both sets
of predictions were saved before either set of labels was opened.
The selection SHA-256 is
`7d947b7631b3d0c2c61e4ba4cd3cbfc21c1e873fc87e0ea48638d513f994fa82`.
Selection receipt (`benchmarks/results/fedot-finalist-confirmation/selection.json`) ·
Phase records (`benchmarks/results/fedot-finalist-confirmation/test-results.json`)

## Results and verification

Confirmation changed the chosen graph in all 20 trials. On CMC it tied
the best starter at weighted F1 0.564802 and trailed both search-only
controls by 0.002492. On Deterding it improved mean and median F1 over
both search-only controls by 0.067436 and 0.067627. It finished 0.023145
below the best starter. The adjusted intervals leave a reliable gain
unestablished for each primary comparison. The ten trials on each
dataset share one holdout.

An independent audit replayed all 300 search windows, all 20 confirmations
and the phase order. It regenerated held-out weighted F1 from the saved
predictions and verified labels with a maximum absolute difference of
`1.11e-16`. It also reproduced the evaluation count summaries, paired
means and medians, and the six adjusted intervals. The workspace passed
186 Rust tests, with 17 pre-existing tests ignored. Formatting and
strict scoped Clippy passed. The Python finalist, timing, native GOLEM
and prior CV regressions passed, including a separate live replay of both
source archives.
Comparison (`benchmarks/results/fedot-finalist-confirmation/comparison.md`) ·
Independent final audit (`benchmarks/results/fedot-finalist-confirmation/checks/independent-final-audit.json`)
