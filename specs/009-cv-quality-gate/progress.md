# CV quality gate implementation and results

The [specification](spec.md), [plan](plan.md), and [tasks](tasks.md) define
the shared search and confirmation protocol. Measurements and audit
receipts are in the local suite (`benchmarks/results/fedot-cv-quality-gate/`).

## Margin and data replay

The selector uses the stored decimal scores and the pinned string
`"0.010"`. Boundary fixtures accepted the exact CV threshold and
rejected the adjacent lower stored value. They also checked reserve ties,
the next eligible finalist, late and failed results, and shared fallback.
The schedule and scoring fixtures checked the shared ledger digest, a
cross-trial shortlist substitution, and a missing sibling choice.

Both official archives reproduced the pinned encoding and group-aware
assignments. Parkinsons Telemonitoring has 900 search, 288 reserve, and
324 holdout rows across 25, 8, and 9 subjects. WISDM Watch has 708 search,
240 reserve, and 240 holdout rows across 30, 10, and 10 participants.
Both reserve and holdout roots are outside the measured suite.
[Source and split pins](../../benchmarks/009-cv-quality-gate/data/sources.json) ·
Boundary log (`benchmarks/results/fedot-cv-quality-gate/checks/exact-boundary.log`) ·
Archive replay (`benchmarks/results/fedot-cv-quality-gate/checks/archive-replay.log`)

## Cutoff

The real 60-second Rust cutoff fixture released its process group in
6.902 ms. The blocked 30-second confirmation preserved its shared
fallback and released its group in 5.826 ms. Both synthetic cold
four-finalist rehearsals finished within the 30-second allowance,
including shortlist construction. Parkinsons took 17.270 s and WISDM
took 15.781 s. Cutoff and rehearsal logs (`benchmarks/results/fedot-cv-quality-gate/checks/`)

## Live fold parity

The release Rust pilot passed live parity against direct FEDOT on both
pinned datasets. The checks covered row IDs, labels, root feature-matrix
digests and pooled weighted F1 within `1e-8`, including all six starters.
Parkinsons log (`benchmarks/results/fedot-cv-quality-gate/checks/uci-parkinsons-telemonitoring-direct-parity.log`) ·
WISDM log (`benchmarks/results/fedot-cv-quality-gate/checks/uci-wisdm-watch-direct-parity.log`)

## Trial 1 search audit

All ten 60-second windows passed both replays before trial 2. Parkinsons
completed 1,893 evaluations over 526 distinct graphs and 26 distinct CV
prediction vectors. WISDM completed 1,851 evaluations over 553 distinct
graphs and 34 distinct vectors. The longest process-group cleanup was
26.921 ms. The largest independent F1 difference was `2.22e-16`.
The shell wrapper was updated during this stage and exited with a parse
error after writing both audit receipts. The next invocation validated
the updated script and used the completed trial 1 records.
Independent trial 1 audit (`benchmarks/results/fedot-cv-quality-gate/checks/search-independent-through-1.json`)

## Full search and shortlist freeze

Independent replay verified all 100 windows, totaling 39,833 admissions
and 39,733 on-time completed evaluations. Each window had one unfinished
evaluation at cutoff. The longest process-group cleanup was 34.604 ms.
Independent CV F1 replay agreed within `2.22e-16`.

All 20 shortlist outcomes matched independent reconstruction of the
original five search digests, pinned starter and diversity-aware
finalist order. Maximum shortlist construction took 0.507 s. The global
receipt hash is
`4943d785f7f836b291f889970c85a34d39d503554566289e767d9db5bfdbcb8f`.
Reserve access began after the global freeze.
Full search audit (`benchmarks/results/fedot-cv-quality-gate/checks/search-independent-through-10.json`) ·
Independent shortlist replay (`benchmarks/results/fedot-cv-quality-gate/checks/shortlists-independent.json`)

## Trial 1 confirmation audit

Each dataset ran one shared confirmation and scored four finalists in
order. The charged shortlist and launch allowance summed to exactly
30 seconds in each trial. The actual charged times were 17.250 s on
Parkinsons and 15.949 s on WISDM. The independent audit matched reserve
row alignment and weighted F1 and replayed both rules from each
ledger. Both rules chose the same winner for each dataset's first trial.
The remaining confirmations started after these checks.
Independent confirmation trial 1 audit (`benchmarks/results/fedot-cv-quality-gate/checks/confirmation-independent-through-1.json`)

## Frozen choices and holdout seal

The 20 confirmations scored all 80 finalists with no fallbacks, failures,
or late results. The longest confirmation charge including shortlist
construction was 17.250 s. Both selectors referenced the same ledger in
every pair. The two policy allowances account for 13,200 s, and the
physical suite received 6,600 s. Confirmation and shortlist execution
used 304.245 s of the 600 s physical allowance.

The suite froze all 40 decisions and both starters at 16:37:58.541 MSK.
Independent replay matched every decision and confirmation digest before
scoring. Both datasets' refit records were saved before either holdout
feature read, and both prediction sets were saved before either label
read. The final replay reproduced weighted F1 within `1.11e-16`.
Confirmation replay (`benchmarks/results/fedot-cv-quality-gate/checks/confirmation-independent-through-10.json`) ·
Frozen choices (`benchmarks/results/fedot-cv-quality-gate/selection.json`) ·
Independent final replay (`benchmarks/results/fedot-cv-quality-gate/checks/independent-final-audit.json`)

## Paired holdout results

| Dataset | Reserve-only mean / median | CV-gated mean / median | Paired mean / median difference | Adjusted interval | Starter |
| --- | ---: | ---: | ---: | ---: | ---: |
| Parkinsons Telemonitoring | 0.468114 / 0.468114 | 0.468114 / 0.468114 | 0 / 0 | [0, 0] | 0.466523 |
| WISDM Watch | 0.711819 / 0.710418 | 0.711819 / 0.710418 | 0 / 0 | [0, 0] | 0.718071 |

All 60 challenger slots cleared the CV margin. The largest CV deficits
were 0.002015 on Parkinsons and 0.004540 on WISDM. The rules selected
the same challenger in every pair, with identical holdout predictions.
These holdouts leave the effect of blocking a reserve-only winner
unmeasured.

| Dataset | Completed search evaluations mean / median | Distinct graphs mean / median | Distinct CV prediction vectors mean / median |
| --- | ---: | ---: | ---: |
| Parkinsons Telemonitoring | 1,946.0 / 2,002.5 | 514.4 / 518.5 | 24.5 / 24.5 |
| WISDM Watch | 2,027.3 / 2,062.5 | 580.4 / 573.5 | 34.5 / 34.0 |

Both datasets averaged four finalist fits and four distinct reserve
prediction vectors per trial, with a median of four in all cases. Per-rule
attribution credits both selectors with the 39,733 completed search
evaluations and 80 completed reserve evaluations.
Full comparison (`benchmarks/results/fedot-cv-quality-gate/comparison.md`)

## Regression checks

Formatting and strict scoped Clippy passed. The serial Rust workspace
run passed 188 tests with 17 pre-existing ignored tests. The scoped
Python batch passed 73 tests. Source replay for 004 through 009, the
four pinned CV evaluator tests and the 13 native GOLEM fixtures passed.
The independent replay scripts are saved with the measurement evidence.
The implementation review scored 96/100. It checked the shared schedule,
ledger binding, reserve and holdout barriers, and prior entry points.
Regression logs and replay tools (`benchmarks/results/fedot-cv-quality-gate/checks/`)
