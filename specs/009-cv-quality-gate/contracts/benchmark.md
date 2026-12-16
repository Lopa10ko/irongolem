# CV quality gate benchmark contract

Extend `benchmarks/fedot_pilot/finalist_benchmark.py` with the
`cv_quality_gate` suite profile, selected by the exact 009 source index
passed to `--pins`. The CLI, split, supervisor, Rust driver and FEDOT
worker must agree on the profile. Reuse the 007–008 command sequence.

| Stage | Required input and acceptance |
| --- | --- |
| `prepare` | Source directory, 009 pins, release binary, fresh suite, and separate reserve and holdout roots. Validate both primary downloads, manifests, groups and exact row assignments before staging. Record `cv_margin` as `"0.010"` in the hashed suite policy. |
| `search --trial` | Suite, pins, binary and pinned source checkouts. Verify both live starter receipts and exclusive timing. Run exactly five 60-second `shared` windows per dataset. The trial 1 audit gates all later trials. |
| `audit-search --through-trial` | Replay each terminal journal against its schedule, exact row IDs, pooled weighted F1 and policy hash. The first audit covers 10 windows across both datasets. The final audit covers 100. |
| `freeze-shortlists` | Verify both datasets' final search audit. Build 20 separately charged shortlist outcomes using benchmark 008's diversity-aware rule. Bind every outcome to its shared windows and live starter receipt in one immutable receipt. |
| `confirm --trial` | Take the reserve root and pinned runtime. Check the global shortlist receipt before any reserve read. Launch one confirmation evaluator per dataset and trial for the remainder of its 30 seconds. |
| `audit-confirm --through-trial` | Verify one journal per dataset and trial. Replay reserve rows and score evidence. Both trial 1 confirmations must pass before continuing. Save exactly 20 terminal outcomes for the full suite. |
| `freeze` | Replay both selection rules on each shared terminal record. Bind all 40 decisions, both best starters, the margin, and the supporting receipts. |
| `score`, `compare` | Score takes reserve and holdout paths, replays the final selection and enforces both read barriers. Compare consumes saved evidence and produces shared-work, gate-decision and paired F1 statistics. |

Only preparation receives the primary source paths. Parity and measured
search receive search paths. `confirm` and `score` receive reserve paths.
Only `score` receives the holdout path. One suite lock covers timed work
and process-group release. Preserve completed terminal keys across a
resume and reject evidence from another trial or profile.

## Shared time and scores

Use the [fixed-time cutoff contract](../../006-fixed-time-benchmark/contracts/timed-benchmark.md).
Admit strictly before the monotonic cutoff and accept complete results
through it. Release each process group within 2.000 seconds, escalating
after 250 ms when required. For each dataset and trial the actual
confirmation launch grant is `30_000_000_000 − shortlist_ns`. If there is
no valid shortlist or the allowance is exhausted, record the terminal
confirmation status without launching a fit. The two selectors reference
one identical shared outcome. Replay can use its saved scores after the
cutoff.

The starter has first priority for exact reserve ties. Break other ties
by the original challenger CV order. The gated selector uses exact decimal
comparisons on unrounded stored weighted F1. The CV threshold is
`starter_cv - 0.010`, inclusive. The reserve requirement is
`challenger_reserve > starter_reserve`. With a valid starter score,
return it when no challenger qualifies. Without a valid starter reserve
score, both selectors use the same flagged provisional CV winner or
record an unavailable choice. Invalid timing disqualifies both outcomes
from paired quality comparisons. Record every outcome.

## Final evidence

Before holdout access, independently reconstruct both decisions and bind
the union of both winners and the starter per dataset. Require both
terminal refits before either feature read and both persisted prediction
sets before either label read. Verify weighted F1 within `1e-8`, per-rule
and paired means and medians, promotion and fallback counts, and the
adjusted group-resampled intervals. Report 330 seconds per policy-trial
and count common physical evaluations once in suite totals.
