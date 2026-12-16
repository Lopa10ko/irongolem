# Fixed-time benchmark progress

**Build** The release Rust executable is pinned at SHA-256
`19a2788c1835e0f4108f9f5726b41c985aaed3743ae43b0ade731392a39414aa`.
The supervisor verifies it against the suite pin before each run.
The benchmark uses pinned FEDOT and GOLEM 0.5.0 on the planned Apple M3
Pro host.

**Input checks** ANN Thyroid and White Wine Quality regenerate the exact
retained rows and all five development folds. The two previous CV data
profiles passed their targeted regressions. Both sealed partitions were
moved outside the benchmark directory before live parity.

**Cutoff checks** The independent process fixtures passed the full
60-second launch window for both entry points. Rust and native GOLEM
released their process groups in 7.4 ms and 7.0 ms respectively. The
blocked-startup fixture released in 5.6 ms. The descendant that ignored
SIGTERM was forcibly ended and the group disappeared after 259.0 ms.
On this Darwin host a group liveness probe can return EPERM during
termination. The supervisor waits for proof that the group is gone.

**Evaluation checks** Both drivers stage the validated fold payload before
sampling a completion timestamp and appending its compact record. The
Rust test preserved 62 completions through an interrupted generation.
The native GOLEM fixture committed 66 before cutoff and excluded the
later higher score. The synthetic root fit that was killed left its
work unconfirmed.

The [benchmark directory](../../benchmarks/results/fedot-fixed-time-benchmark/)
holds the actual process fixture records, parity, timed runs and final
comparison. Spec Kit tasks are checked off after evidence is available.

**Live parity** Both datasets passed direct FEDOT fold checks for
row-aligned labels, root matrix digests and pooled F1. The independent
starter receipts compared both drivers' six starter evaluations.
The first direct validation loaded NumPy before the thread pin.
Parity now loads it after evaluator initialization.

**Seed 1 gate** All four runs passed independent journal and fit replay,
schedule and cleanup checks, and the final freeze validator. Thyroid
recorded 164 completed and 164 distinct Rust evaluations versus 144
and 73 for GOLEM. Wine Quality recorded 130 and 130 for Rust versus
123 and 62 for GOLEM. The remaining schedule used the same pins and
kept those four records. [Seed 1 audit](../../benchmarks/results/fedot-fixed-time-benchmark/checks/seed1-audit.json)

## Full suite

All 40 runs used the 60-second window and passed journal replay in the
scheduled order without overlap. Cleanup took at most 31.1 ms. The
deadline interrupted 36 evaluations. There were zero recorded failures
and zero late completions. Rust reused fitness 2,377 times, excluded
from completed evaluation counts. [All-run audit](../../benchmarks/results/fedot-fixed-time-benchmark/checks/all-run-audit.json)

The freeze receipt bound both starters and all 40 winners before either
holdout was opened. Both datasets' refits finished before the first test
feature read. Both prediction sets were saved before either test-label
read. The SHA-256 of the selection was
`60ca625969b5bc39828d63843f198d7ec3bb9161f51b30924425dcafa6a13dc8`.
[Selection receipt](../../benchmarks/results/fedot-fixed-time-benchmark/selection.sha256)

| Dataset | Rust completed / distinct | GOLEM completed / distinct | Mean test F1 Rust | Mean test F1 GOLEM | Best starter test F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| ANN Thyroid | 1,652 / 1,652 | 1,421 / 794 | 0.949631 | 0.952028 | 0.945135 |
| White Vinho Verde Wine Quality | 1,323 / 1,323 | 1,202 / 681 | 0.566557 | 0.569607 | 0.570255 |

Distinct counts are summed across ten runs per driver and dataset. Rust
completed 13.4% more evaluations and covered 2.02 times as many distinct
graphs per run across the suite. Both drivers beat the best starter on
Thyroid under the adjusted confidence intervals. All three Wine Quality
intervals cross zero, as does the Thyroid Rust–GOLEM interval. No quality
contrast established a direction across the suite. These measurements
apply to the two search policies with FEDOT fitting and scoring on this
CPU host. [Full comparison](../../benchmarks/results/fedot-fixed-time-benchmark/comparison.md)

## Final verification

An independent audit replayed the timed journals and the freeze and test
phase records, checked all 20 pairs, recomputed weighted F1 from the saved
predictions and labels, and reproduced the six adjusted intervals. The
maximum absolute F1 discrepancy was `1.11e-16`.
[Independent test audit](../../benchmarks/results/fedot-fixed-time-benchmark/independent-test-audit.json)

Formatting and scoped strict Clippy passed. The targeted checks passed for
the Rust pilot (9), Rust bounded search (19), Python timing (11), Python
freeze and reporting (20), and the Python data, evaluator and baseline
fixtures (30). The full serial workspace suite failed twice at
`test_minimal_valid_evals` in the reproduction controller. The same test
passed in isolation. The Spec Kit convergence review found no outstanding
benchmark requirement. [Workspace test log](../../benchmarks/results/fedot-fixed-time-benchmark/checks/rust-workspace.log)
