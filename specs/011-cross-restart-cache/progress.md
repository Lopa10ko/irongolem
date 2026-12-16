# Cross-restart evaluation cache

[Specification](spec.md) · [Plan](plan.md) · [Tasks](tasks.md) · [Source pins](../../benchmarks/011-cross-restart-cache/data/sources.json)

## Scope and implementation

The control is current `distinct-v1` Rust with fresh evaluators. The
treatment reuses completed Rust CV results within the same trial across the
five restarts. Both arms use the Spec 009 diversity-aware shortlist and
reserve-only winner selection. Implementation acceptance uses one paired
trial on each new group-aware dataset. The benchmark ends after the
development comparison with both holdouts sealed.

The Rust callback loads earlier terminal records under the current deadline
and revalidates the workload and result. Replay authenticates the
predecessor files and compares row fingerprints, labels and fitness to
the source evaluation. It checks worker events for zero root or node fits
on hits. An incomplete result remains incomplete at cutoff. Rust JSON
uses round-trip float parsing so stored scores keep their exact values
when reused.

## Preflight

Independent source replay matched both archive/encoding fingerprints and
both frozen split documents. The dedicated source tests passed three checks.
The focused Python regression batch passed 83 tests. Rust workspace tests
passed 192 with 17 pre-existing ignored, including 16 benchmark tests.
Formatting and strict scoped Clippy passed.

The first live Parkinson parity rehearsal caught a binary scoring mismatch
in the independent parity helper. The runtime already used weighted F1 for
the two new datasets. The helper now uses sklearn weighted F1 for these
binary cases, as it did for Spec 010. The release fingerprint was restaged
after formatting. The first holdout remained sealed, and no search or
reserve scoring ran against that rehearsal suite.

Both datasets passed live parity after that fix, including all six
starters, the fold rows and predictions, the root feature fingerprints,
and pooled weighted F1 within `1e-8`. The two live cutoff fixtures
released the Rust and GOLEM process groups in 8.312 ms and 10.012 ms,
respectively. The final formatting-only rebuild is pinned in the measured
suite policy. No repository knowledge graph was available. Source review
and the actual runner served as navigation and verification.

## Measured search

The runner stages the control first on Parkinson and the cached arm first
on Anuran. Both get all five seeds and the same grants. The preceding
terminal receipt checks run as orchestration. Rust loads the evaluation
data and performs lookup inside the grant. Earlier unused seconds from an
exhausted catalogue are discarded.

All 20 windows passed replay. Maximum measured search process cleanup was
23.006 ms. Both cache-enabled arms exhausted the 1,110-graph catalogue.
Cached Rust completed 8,166 evaluations, including 5,946 hits, compared
with 3,492 completed evaluations on current Rust. Confirmed root fits fell
from 17,472 to 11,109, a reduction of 36.4%. Of the hits, 3,886 also
matched a fresh evaluation in the control arm exactly. The independent
check authenticated every hit against an earlier fresh result in its own
arm and checked that it dispatched zero worker folds.
Search receipt (`benchmarks/results/fedot-cross-restart-cache/checks/search-through-1.json`)

## Frozen results

The four shortlists froze before either reserve opened. Each arm fit and
scored all four finalists within its 30-second allowance. The benchmark
froze four decisions and two starters. Both policies picked the same
graph on each dataset.

| Dataset | Current / cached distinct graphs | Current / cached distinct CV vectors | Both winners' reserve F1 | Best starter reserve F1 |
| --- | ---: | ---: | ---: | ---: |
| Parkinson replicated acoustics | 434 / 1,110 | 24 / 29 | 0.828571 | 0.828571 |
| Anuran Calls | 725 / 1,110 | 32 / 33 | 0.948927 | 0.905180 |

Mean and median reserve F1 were both 0.888749 for each policy. Both beat
the best starter on Anuran and tied it on Parkinson. The paired reserve
differences were zero. There was one frozen development split per dataset.
Both holdouts retained mode 000. Neither holdout supplied features,
labels, refits or scores to the measured workflow.
Comparison (`benchmarks/results/fedot-cross-restart-cache/comparison.md`) ·
Frozen selection (`benchmarks/results/fedot-cross-restart-cache/selection.json`) ·
Independent audit (`benchmarks/results/fedot-cross-restart-cache/checks/independent-audit.json`)

## Convergence

All seven tasks have acceptance evidence. The final targeted suite passed
six checks, including a changed sibling shortlist receipt. Self-review
scored 96/100 after checking exact hit provenance, clock boundaries,
worker-fit accounting, parity and phase receipts. The retained uncertainty
is quality reproducibility across additional group-aware splits.
Targeted checks (`benchmarks/results/fedot-cross-restart-cache/checks/cross-restart-fixtures.log`)
