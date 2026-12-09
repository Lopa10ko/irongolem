# Pinned branching FEDOT benchmark

UCI Optical Recognition of Handwritten Digits, 2,867 training rows, 956 validation rows and 1,797 sealed test rows. Weighted F1 is reported on a 0–1 scale.

Official test partition. Validation split seed 43. Row assignment SHA-256 fe67ef208302f2c43797c6bd15628ca0382b5ca2e62b6ba4132044024537a7f2.

Best starter e9773e8dbbe415d94825ce00dc6f9267746389d14977081b85dbca5eca939786 (starter 4). Validation F1 **0.987463**, test F1 **0.978862**.

## Per-seed gains

| Seed | Driver | Winner ID | Graph | Attempts / steps | Stop | Validation F1 | Δ Validation | Test F1 | Δ Test |
| ---: | --- | ---: | --- | ---: | --- | ---: | ---: | ---: | ---: |
| 1 | rust | 13 | d9098f47b012 | 60 / 9 | evaluation_limit | 0.987466 | +0.000004 | 0.970488 | -0.008374 |
| 1 | golem | 14 | d9098f47b012 | 60 / 9 | evaluation_limit | 0.987466 | +0.000004 | 0.970488 | -0.008374 |
| 2 | rust | 15 | d9098f47b012 | 60 / 9 | evaluation_limit | 0.987466 | +0.000004 | 0.970488 | -0.008374 |
| 2 | golem | 3 | e9773e8dbbe4 | 60 / 9 | evaluation_limit | 0.987463 | +0.000000 | 0.978862 | +0.000000 |
| 3 | rust | 20 | 41d962ddc5f8 | 60 / 9 | evaluation_limit | 0.987466 | +0.000004 | 0.970488 | -0.008374 |
| 3 | golem | 3 | e9773e8dbbe4 | 60 / 9 | evaluation_limit | 0.987463 | +0.000000 | 0.978862 | +0.000000 |
| 4 | rust | 21 | 41d962ddc5f8 | 60 / 9 | evaluation_limit | 0.987466 | +0.000004 | 0.970488 | -0.008374 |
| 4 | golem | 3 | e9773e8dbbe4 | 60 / 9 | evaluation_limit | 0.987463 | +0.000000 | 0.978862 | +0.000000 |
| 5 | rust | 9 | d9098f47b012 | 60 / 9 | evaluation_limit | 0.987466 | +0.000004 | 0.970488 | -0.008374 |
| 5 | golem | 3 | e9773e8dbbe4 | 60 / 9 | evaluation_limit | 0.987463 | +0.000000 | 0.978862 | +0.000000 |
| 6 | rust | 18 | d9098f47b012 | 60 / 9 | evaluation_limit | 0.987466 | +0.000004 | 0.970488 | -0.008374 |
| 6 | golem | 9 | d9098f47b012 | 60 / 9 | evaluation_limit | 0.987466 | +0.000004 | 0.970488 | -0.008374 |
| 7 | rust | 14 | d9098f47b012 | 60 / 9 | evaluation_limit | 0.987466 | +0.000004 | 0.970488 | -0.008374 |
| 7 | golem | 3 | e9773e8dbbe4 | 60 / 9 | evaluation_limit | 0.987463 | +0.000000 | 0.978862 | +0.000000 |
| 8 | rust | 15 | d9098f47b012 | 60 / 9 | evaluation_limit | 0.987466 | +0.000004 | 0.970488 | -0.008374 |
| 8 | golem | 13 | d9098f47b012 | 60 / 9 | evaluation_limit | 0.987466 | +0.000004 | 0.970488 | -0.008374 |
| 9 | rust | 6 | d9098f47b012 | 60 / 9 | evaluation_limit | 0.987466 | +0.000004 | 0.970488 | -0.008374 |
| 9 | golem | 3 | e9773e8dbbe4 | 60 / 9 | evaluation_limit | 0.987463 | +0.000000 | 0.978862 | +0.000000 |
| 10 | rust | 16 | d9098f47b012 | 60 / 9 | evaluation_limit | 0.987466 | +0.000004 | 0.970488 | -0.008374 |
| 10 | golem | 47 | d9098f47b012 | 60 / 9 | evaluation_limit | 0.987466 | +0.000004 | 0.970488 | -0.008374 |

## Paired held-out result

Eligible 60-attempt pairs **10 / 10**. Distinct validation-winning graphs **3** across all runs.

| Driver | Validation W / T / L / unavailable | Test W / T / L / unavailable | Paired mean test gain | 95% bootstrap interval |
| --- | --- | --- | ---: | --- |
| rust | 10 / 0 / 0 / 0 | 0 / 0 / 10 / 0 | -0.008374 | -0.014078 to -0.002809 |
| golem | 4 / 6 / 0 / 0 | 0 / 6 / 4 / 0 | -0.003350 | -0.005631 to -0.001124 |

Intervals use 2,000 class-stratified test-row bootstrap replicates, seed 104729. Every graph and seed uses the same rows within a replicate. The intervals describe held-out row uncertainty conditional on this split and these winners.

## Shared attempt checkpoints

F1 and elapsed time are means across the seed pairs that reached the checkpoint. Time ends when all results in the prefix were available.

| Attempts | Seed pairs | Rust best F1 | GOLEM best F1 | Rust elapsed s | GOLEM elapsed s |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 6 | 10 | 0.987463 | 0.987463 | 1.882087 | 2.394847 |
| 12 | 10 | 0.987463 | 0.987463 | 2.816348 | 3.696747 |
| 24 | 10 | 0.987466 | 0.987464 | 4.859464 | 6.446741 |
| 36 | 10 | 0.987466 | 0.987464 | 6.922612 | 9.282401 |
| 48 | 10 | 0.987466 | 0.987464 | 9.129374 | 12.112137 |
| 60 | 10 | 0.987466 | 0.987464 | 11.367930 | 14.979808 |

## Work and policy

| Driver | Attempts | Successes | Failures | Reused scores | Rejections | Node fits | Distinct evaluated graphs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rust | 600 | 600 | 0 | 427 | 0 | 1814 | 63 |
| golem | 600 | 600 | 0 | 0 | 0 | 1958 | 166 |

Mean seconds per run, with each driver executed serially under the common CPU settings.

| Driver | Startup | Search | Evolution | FEDOT fit | FEDOT score | Exchange | Evaluator other | Dispatcher other |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rust | 3.344115 | 11.367938 | 0.000517 | 7.401693 | 2.819187 | 0.054120 | 1.092421 | 0.000000 |
| golem | 3.303702 | 14.985726 | 0.055242 | 6.847012 | 2.249337 | 0.000000 | 1.093167 | 4.735735 |

- **rust** two-way tournament sampled from the current population, uniform available family and destination, retain best individuals across parents and offspring.
- **golem** native GOLEM tournament selection (passes through when all parents are requested), uniform available family and destination, fixed mutation probability 1, generational replacement, no crossover or elitism, deduplication by individual UID, sequential cleanup and GC. The native GOLEM proportional controller retries toward 90% valid offspring, with a population limit of six.

### Novel offspring

- **rust deeper linear** seed 3, individual 18, parent 14, edit insertion, graph 88dea92e033d2ce5a18c5c96839eb4af2bcdd6eb5a28216e7574948d428006fa.
- **rust branching** seed 1, individual 6, parent 2, edit branch, graph 8cbc7da5a3371cabcf1e640cce18889a35b262a5c10ff95e7cfba069d01ee4a1.
- **golem deeper linear** seed 1, individual 32, parent 26, edit insertion, graph 369482c8af03c361e5d116c297dad2e435dd005ab057c0a4681f5c36baf21763.
- **golem branching** seed 1, individual 11, parent 5, edit replacement, graph 4fc455d6be47ca3dd7023d1c72846c6647393f6275f3d862090e1f8490532ffa.

## Sealed test scoring

| Graph | Refit s | Prediction s | Metric s | Node fits | Test F1 | Outcome |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 41d962ddc5f8 | 1.373816 | 0.124374 | 0.002508 | 4 | 0.970488 | scored |
| d9098f47b012 | 0.245257 | 0.116727 | 0.001584 | 3 | 0.970488 | scored |
| e9773e8dbbe4 | 0.121413 | 0.057143 | 0.001557 | 2 | 0.978862 | scored |

Selection receipt b0f5433aff466a5ffa779d852408b11c109dc4c59628cdf08bdeab47e054fdd0. The [test record](test-results.json) preserves the refit, feature access, prediction and label access timestamps. [Raw runs](runs) preserve per-individual timings, lineage, fitness and errors.
