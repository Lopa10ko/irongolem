# Why more evaluations did not improve held-out F1

The fixed-fit benchmark gave each driver 60 submissions and 300 confirmed
root fits per run. Rust evaluated 60 distinct graph IDs every time. GOLEM
averaged 36.6 on both datasets. The comparison below uses the 40 frozen
records from that benchmark. [Run protocol](../005-rust-search-policy/spec.md) ·
[Measured comparison](../../benchmarks/results/fedot-rust-search-policy/comparison.md)

## Graph coverage and prediction coverage

An out-of-fold (OOF) prediction vector contains one predicted class per
development row, ordered by source row ID. Multiple distinct graphs
can give the same vector and therefore the same pooled weighted F1 on
these folds.

| Dataset | Driver | Mean distinct graph IDs per run | Mean distinct OOF vectors per run | Distinct graph IDs across 10 runs | Distinct OOF vectors across 10 runs |
| --- | --- | ---: | ---: | ---: | ---: |
| Vertebral Column | Rust | 60.0 | 15.8 | 175 | 25 |
| Vertebral Column | GOLEM | 36.6 | 14.5 | 166 | 28 |
| Waveform Version 1 | Rust | 60.0 | 13.4 | 124 | 20 |
| Waveform Version 1 | GOLEM | 36.6 | 16.5 | 166 | 36 |

On Waveform, all 20 prediction vectors Rust produced across the ten runs
also occurred in GOLEM's runs. The searches also differed in which roots
they explored. Rust used `logit` in 489 of 540 post-starter submissions on
Waveform and 469 of 540 on Vertebral. GOLEM used it 278 of 540 times on
each dataset. These counts describe where each driver sampled the
catalogue. [Run records](../../benchmarks/results/fedot-rust-search-policy/)

## Waveform never displaced the best starter

Across both drivers, none of the 1,080 post-starter evaluations exceeded
the CV F1 of the best starter, `normalization → logit`. Rust had 87
post-starter evaluations that exactly matched the starter's OOF vector
and F1. GOLEM had 63. All 20 runs selected the starter at CV F1
**0.865746**. Its held-out F1 was **0.890710**. All test comparisons
therefore used the same graph on this dataset.
[Frozen selection](../../benchmarks/results/fedot-rust-search-policy/selection.json) ·
[Held-out results](../../benchmarks/results/fedot-rust-search-policy/test-results.json)

## Vertebral selected a one-row CV gain

The best starter, `scaling → poly_features → logit`, had CV F1
**0.756717**. Rust's 203 post-starter evaluations with higher CV F1
produced three distinct OOF vectors. Its three winning graph IDs all
produced the same one of those vectors. Compared with the starter, it
changed one of the 248 development predictions and raised CV F1 to
**0.760912**. After refitting, the three winners matched the starter on
every one of the 62 test predictions and all scored **0.772551**.

GOLEM beat Rust on seeds 2, 8 and 10. Its two winning graph IDs in those
pairs shared a CV F1 of **0.756966** and a test F1 of **0.784491**. Rust
evaluated the exact GOLEM winner from seeds 2 and 8 in nine of its ten
runs, including both of those paired seeds. It evaluated graphs with
the same OOF vector as both of GOLEM's test-improving winners in all
ten runs. The recorded CV criterion preferred Rust's one-row
improvement. [Frozen selection](../../benchmarks/results/fedot-rust-search-policy/selection.json) ·
[Held-out predictions](../../benchmarks/results/fedot-rust-search-policy/test-predictions.json)

## What the existing evidence supports

The extra graph evaluations increased structural coverage within a run.
They yielded few additional prediction vectors on Vertebral and fewer on
Waveform. On Vertebral, the order of the refitted graphs on the holdout
differed from the order of their CV scores. Selection over a finite CV
sample can favor changes that fail to transfer to fresh rows. These
records describe two frozen splits and contain test predictions only for
frozen choices. They establish the observed selection behavior and leave
the potential test scores of other graphs unknown.
[Model selection and evaluation](https://jmlr.org/papers/v11/cawley10a.html)

The prior time measurements also matter for the next benchmark. Adding
recorded startup and search time yields means of **20.18 s Rust versus
24.63 s GOLEM** on Vertebral and **36.84 s versus 44.35 s** on Waveform.
The largest observed sum was **46.20 s**. These are measurements for
completing 60 submissions under the old cap. An equal-time run can
directly measure how many evaluations and distinct prediction vectors
each driver can complete under the same deadline.
[Run records](../../benchmarks/results/fedot-rust-search-policy/)

## Audit method

Reconciled every run with its digest in the frozen selection. Checked
its 60 evaluations, five fold results per evaluation, fit counts,
score-row digests and earliest best winner. Reconstructed exact label
vectors by source row ID, then counted graph IDs and vectors within
each run and across each driver's ten runs. Compared the saved
refitted predictions with the starter only on scored holdouts. All
calculations used existing records. [Independent fit audit](../../benchmarks/results/fedot-rust-search-policy/checks/all-independent-run-audit.json) ·
[Independent test audit](../../benchmarks/results/fedot-rust-search-policy/independent-test-audit.json)
