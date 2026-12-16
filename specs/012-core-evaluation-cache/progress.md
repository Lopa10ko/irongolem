# Rust cache integration

The orchestrator owns the Rust core, pilot integration and suite. A split
assignment subagent pinned both rotated development partitions. A separate
read-only review traced population extension to the GOLEM 0.5.0 tests.
The checkout had no Understand Anything graph. Source and pinned fixtures
served as the reference. Spec Kit 1.4.0 selected this directory for the
spec, plan and task checks.

## Native checks

The failing bounded test first reported missing `EvaluationCache` and
`CpuEvaluator`. The integrated suite then passed 23 bounded tests and
16 pilot tests. The native fixture compares complete results across five
seeds. It evaluated the 20 graphs once each and skipped dispatch in the
next four searches. A mixed batch retried a failure and a nonfinite score.
Strict Clippy passed. The first serial workspace run reproduced the older
`test_minimal_valid_evals` failure. The same test binary failed 6 of 20
isolated invocations. Track the independent native repair in Spec 013.

## Replication

The policy SHA-256 is `112e4726e740f0627024e0f91a77943bb076a66c29b486c499343b068c2a65a1`.
The release binary SHA-256 is `26d25a967bcde743613eca98fd65aaf77164b57c9a24cd9f7dd636f70bc8dd88`.
The six pin checks and 84 benchmark regression cases passed. Live parity
matched direct FEDOT on both datasets, including the six starters, five
folds, shuffled branches and failed folds.

## Timing, verification and winner selection

Both 60-second cutoff fixtures stopped correctly. Rust and GOLEM cleanup
took 7.262 and 6.780 ms respectively. The 20 valid search receipts had at
most 19.270 ms of cleanup. The runner froze four shortlists before either
reserve opened. Each arm refit and scored four finalists inside its
30-second window. All four decisions and two starters froze together.
Neither holdout was scored. The original and repeated holdout roots
retained mode 000. The independent replay uses only directory permissions
for the holdout check.

The independent audit (`benchmarks/results/fedot-core-evaluation-cache/checks/independent-audit.json`)
matched all 6,240 hits to earlier fresh results and verified zero worker
fits for every hit. Of these, 3,215 also matched fresh control evaluations.
A second replay returned identical evidence. The selection SHA-256 is
`c3390d0975538ec086fdcbb4b4701619cd4f63d2bd661d7e76d15bb7817dd697`.

## Development results

Each cell gives current Rust followed by cached Rust. Each arm received
5 × 60 seconds of search and 30 seconds for confirmation on each dataset.
Unused time was discarded.

| Dataset | Completed | Cache hits | Distinct graphs | Distinct CV prediction vectors | Confirmed search root fits |
| --- | ---: | ---: | ---: | ---: | ---: |
| Parkinson | 1,631 / 4,106 | 0 / 2,996 | 387 / 1,110 | 18 / 29 | 8,165 / 5,555 |
| Anuran | 1,757 / 4,354 | 0 / 3,244 | 458 / 1,110 | 27 / 34 | 8,795 / 5,554 |
| Mean and median per dataset | 1,694 / 4,230 | 0 / 3,120 | 422.5 / 1,110 | 22.5 / 31.5 | 8,480 / 5,554.5 |

Confirmed root fit invocations fell 34.5% from 16,960 to 11,109. At
cutoff, 10 control and 6 cached evaluations were incomplete. Each had
one unknown root fit. No completed evaluation failed or arrived late.
Cached search used 238.443 seconds on Parkinson and 211.290 on Anuran.
Control search used 300 seconds on each. Both cached arms covered the
catalogue by the fourth restart. The fifth used zero fits. A hit counts
as a completed evaluation and contributes no new evidence about a graph.

| Dataset | Best starter reserve F1 | Current Rust | Cached Rust | Gain over starter for either |
| --- | ---: | ---: | ---: | ---: |
| Parkinson | 0.726196 | 0.790210 | 0.790210 | +0.064014 |
| Anuran | 0.896947 | 0.896947 | 0.896947 | 0.000000 |
| Mean and median | 0.811572 | 0.843579 | 0.843579 | +0.032007 |

The winner was the same graph for both arms on each dataset. The
paired mean and median F1 difference were both zero. The [011 replay](../011-cross-restart-cache/progress.md)
also found equal winners, but the gain over the starter switched datasets.
The larger search increased prediction coverage under both assignments.
The reserve selects the winner, and the two assignments share development
rows. These results establish neither a reliable quality gain nor an
estimate of test F1.

## Handoff

The comparison (`benchmarks/results/fedot-core-evaluation-cache/comparison.md`),
receipts (`benchmarks/results/fedot-core-evaluation-cache/checks/`),
measured binary and source snapshot are local experiment outputs.
The release used for all windows preceded the separate general-optimizer
work in [013](../013-native-evolution/progress.md) and later CPU pool and
batch allocation refinements. Those changes passed native regression
checks. The timing figures apply to the pinned release only. The 012
control is current Rust without reuse. No new Python GOLEM speed ratio
or GPU result follows from this comparison.
