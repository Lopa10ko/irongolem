# Pinned branching FEDOT benchmark

UCI Steel Plates Faults, 1,164 training rows, 388 validation rows and 389 sealed test rows. Weighted F1 is reported on a 0–1 scale.

Best starter 295fcc8136e964ca15c1327bf7ca29172c0f4d641ce03774ee4dae3789d86bef (starter 5). Validation F1 **0.733407**, test F1 **0.741101**.

## Per-seed gains

| Seed | Driver | Winner ID | Graph | Attempts / steps | Stop | Validation F1 | Δ Validation | Test F1 | Δ Test |
| ---: | --- | ---: | --- | ---: | --- | ---: | ---: | ---: | ---: |
| 1 | rust | 14 | b3e0292b08fd | 60 / 9 | evaluation_limit | 0.735864 | +0.002457 | 0.721682 | -0.019420 |
| 1 | golem | 46 | e1bb37665c6d | 60 / 9 | evaluation_limit | 0.733603 | +0.000197 | 0.729891 | -0.011210 |
| 2 | rust | 57 | fec73a0a022c | 60 / 9 | evaluation_limit | 0.734246 | +0.000840 | 0.737450 | -0.003651 |
| 2 | golem | 16 | d4ede5cb2852 | 60 / 9 | evaluation_limit | 0.734246 | +0.000840 | 0.737450 | -0.003651 |
| 3 | rust | 32 | d4ede5cb2852 | 60 / 9 | evaluation_limit | 0.734246 | +0.000840 | 0.737450 | -0.003651 |
| 3 | golem | 10 | e1bb37665c6d | 60 / 9 | evaluation_limit | 0.733603 | +0.000197 | 0.729891 | -0.011210 |
| 4 | rust | 52 | 80a9a4f7c822 | 60 / 9 | evaluation_limit | 0.735864 | +0.002457 | 0.721682 | -0.019420 |
| 4 | golem | 55 | b3834de5aed8 | 60 / 9 | evaluation_limit | 0.734207 | +0.000801 | 0.733619 | -0.007482 |
| 5 | rust | 48 | 328a59591ca5 | 60 / 9 | evaluation_limit | 0.735864 | +0.002457 | 0.721682 | -0.019420 |
| 5 | golem | 4 | 295fcc8136e9 | 60 / 9 | evaluation_limit | 0.733407 | +0.000000 | 0.741101 | +0.000000 |
| 6 | rust | 41 | e52d8bac0dea | 60 / 9 | evaluation_limit | 0.734329 | +0.000922 | 0.732815 | -0.008287 |
| 6 | golem | 4 | 295fcc8136e9 | 60 / 9 | evaluation_limit | 0.733407 | +0.000000 | 0.741101 | +0.000000 |
| 7 | rust | 46 | e1bb37665c6d | 60 / 9 | evaluation_limit | 0.733603 | +0.000197 | 0.729891 | -0.011210 |
| 7 | golem | 4 | 295fcc8136e9 | 60 / 9 | evaluation_limit | 0.733407 | +0.000000 | 0.741101 | +0.000000 |
| 8 | rust | 51 | 970431ea5bad | 60 / 9 | evaluation_limit | 0.736302 | +0.002895 | 0.722448 | -0.018654 |
| 8 | golem | 44 | 6b0e9e9c99a7 | 60 / 9 | evaluation_limit | 0.736557 | +0.003150 | 0.729891 | -0.011210 |
| 9 | rust | 41 | e6b285b344d2 | 60 / 9 | evaluation_limit | 0.736302 | +0.002895 | 0.722448 | -0.018654 |
| 9 | golem | 12 | dbd1ea126826 | 60 / 9 | evaluation_limit | 0.735864 | +0.002457 | 0.721682 | -0.019420 |
| 10 | rust | 24 | b3e0292b08fd | 60 / 9 | evaluation_limit | 0.735864 | +0.002457 | 0.721682 | -0.019420 |
| 10 | golem | 4 | 295fcc8136e9 | 60 / 9 | evaluation_limit | 0.733407 | +0.000000 | 0.741101 | +0.000000 |

## Paired held-out result

Eligible 60-attempt pairs **10 / 10**. Distinct validation-winning graphs **13** across all runs.

| Driver | Validation W / T / L / unavailable | Test W / T / L / unavailable | Paired mean test gain | 95% bootstrap interval |
| --- | --- | --- | ---: | --- |
| rust | 10 / 0 / 0 / 0 | 0 / 0 / 10 / 0 | -0.014179 | -0.028905 to +0.000002 |
| golem | 6 / 4 / 0 / 0 | 0 / 4 / 6 / 0 | -0.006418 | -0.014101 to +0.000689 |

Intervals use 2,000 class-stratified test-row bootstrap replicates, seed 104729. Every graph and seed uses the same rows within a replicate. The intervals describe held-out row uncertainty conditional on this split and these winners.

## Shared attempt checkpoints

F1 and elapsed time are means across the seed pairs that reached the checkpoint. Time ends when all results in the prefix were available.

| Attempts | Seed pairs | Rust best F1 | GOLEM best F1 | Rust elapsed s | GOLEM elapsed s |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 6 | 10 | 0.733407 | 0.733407 | 1.213441 | 1.681992 |
| 12 | 10 | 0.733407 | 0.733426 | 1.508132 | 2.418637 |
| 24 | 10 | 0.733692 | 0.733756 | 2.201429 | 3.960256 |
| 36 | 10 | 0.734080 | 0.733756 | 2.974762 | 5.497825 |
| 48 | 10 | 0.734599 | 0.734091 | 3.744913 | 7.023592 |
| 60 | 10 | 0.735249 | 0.734171 | 4.540758 | 8.581665 |

## Work and policy

| Driver | Attempts | Successes | Failures | Reused scores | Rejections | Node fits | Distinct evaluated graphs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rust | 600 | 600 | 0 | 388 | 0 | 2079 | 112 |
| golem | 600 | 600 | 0 | 0 | 0 | 1958 | 166 |

Mean seconds per run, with each driver executed serially under the common CPU settings.

| Driver | Startup | Search | Evolution | FEDOT fit | FEDOT score | Exchange | Evaluator other | Dispatcher other |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rust | 2.983374 | 4.540764 | 0.000394 | 2.759194 | 0.774307 | 0.023881 | 0.982988 | 0.000000 |
| golem | 2.893147 | 8.587977 | 0.053959 | 2.168177 | 0.763014 | 0.000000 | 0.984004 | 4.615031 |

- **rust** two-way tournament sampled from the current population, uniform available family and destination, retain best individuals across parents and offspring.
- **golem** native GOLEM tournament selection (passes through when all parents are requested), uniform available family and destination, fixed mutation probability 1, generational replacement, no crossover or elitism, deduplication by individual UID, sequential cleanup and GC. Reproduction uses the native GOLEM proportional controller retries toward 90% valid offspring, with a population limit of six.

### Novel offspring

- **rust deeper linear** seed 1, individual 10, parent 4, edit insertion, graph 523dcb351c9f06f1e7b9096830b7971077ea16a11fc7a65e5debb7e685a885e2.
- **rust branching** seed 1, individual 6, parent 1, edit branch, graph 6e893754577af8da9e9f2b114d3f34ada4307222bc6590d4519d6e9609120a12.
- **golem deeper linear** seed 1, individual 32, parent 26, edit insertion, graph 369482c8af03c361e5d116c297dad2e435dd005ab057c0a4681f5c36baf21763.
- **golem branching** seed 1, individual 11, parent 5, edit replacement, graph 4fc455d6be47ca3dd7023d1c72846c6647393f6275f3d862090e1f8490532ffa.

## Sealed test scoring

| Graph | Refit s | Prediction s | Metric s | Node fits | Test F1 | Outcome |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 295fcc8136e9 | 1.383658 | 0.008801 | 0.020829 | 3 | 0.741101 | scored |
| 328a59591ca5 | 0.083075 | 0.016500 | 0.001003 | 6 | 0.721682 | scored |
| 6b0e9e9c99a7 | 0.089116 | 0.008996 | 0.000886 | 5 | 0.729891 | scored |
| 80a9a4f7c822 | 0.080332 | 0.016157 | 0.000901 | 6 | 0.721682 | scored |
| 970431ea5bad | 0.101766 | 0.015327 | 0.000875 | 4 | 0.722448 | scored |
| b3834de5aed8 | 0.110374 | 0.009004 | 0.000873 | 5 | 0.733619 | scored |
| b3e0292b08fd | 0.080810 | 0.015729 | 0.000884 | 5 | 0.721682 | scored |
| d4ede5cb2852 | 0.086872 | 0.008497 | 0.000871 | 4 | 0.737450 | scored |
| dbd1ea126826 | 0.075474 | 0.015354 | 0.000860 | 4 | 0.721682 | scored |
| e1bb37665c6d | 0.097259 | 0.015945 | 0.000878 | 4 | 0.729891 | scored |
| e52d8bac0dea | 0.103647 | 0.015798 | 0.000877 | 5 | 0.732815 | scored |
| e6b285b344d2 | 0.102871 | 0.015268 | 0.000870 | 5 | 0.722448 | scored |
| fec73a0a022c | 0.102894 | 0.015844 | 0.000863 | 5 | 0.737450 | scored |

Selection receipt cfe9d9cee00f70f48dcedbe6b052e0d2ea3caf9616c9f301642796d3c734a813. The [test record](test-results.json) preserves the refit, feature access, prediction and label access timestamps. [Raw runs](runs) preserve per-individual timings, lineage, fitness and errors.
