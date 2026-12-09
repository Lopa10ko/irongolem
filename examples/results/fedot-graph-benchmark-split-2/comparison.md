# Pinned branching FEDOT benchmark

UCI Steel Plates Faults, 1,164 training rows, 388 validation rows and 389 sealed test rows. Weighted F1 is reported on a 0–1 scale.

Split seeds 44 for test and 45 for validation. Row assignment SHA-256 f35cf0edc71157ad153cb940aabe997e5b0cbbff02ea19d3bc8e1c3156f5d58e.

Best starter 295fcc8136e964ca15c1327bf7ca29172c0f4d641ce03774ee4dae3789d86bef (starter 5). Validation F1 **0.739716**, test F1 **0.684053**.

## Per-seed gains

| Seed | Driver | Winner ID | Graph | Attempts / steps | Stop | Validation F1 | Δ Validation | Test F1 | Δ Test |
| ---: | --- | ---: | --- | ---: | --- | ---: | ---: | ---: | ---: |
| 1 | rust | 50 | 58d456684860 | 60 / 9 | evaluation_limit | 0.751227 | +0.011512 | 0.692413 | +0.008360 |
| 1 | golem | 4 | 295fcc8136e9 | 60 / 9 | evaluation_limit | 0.739716 | +0.000000 | 0.684053 | +0.000000 |
| 2 | rust | 56 | 2da7d31e9942 | 60 / 9 | evaluation_limit | 0.748408 | +0.008693 | 0.689434 | +0.005381 |
| 2 | golem | 41 | 862499aefce5 | 60 / 9 | evaluation_limit | 0.753628 | +0.013912 | 0.687233 | +0.003180 |
| 3 | rust | 54 | b047cc0b7e77 | 60 / 9 | evaluation_limit | 0.748408 | +0.008693 | 0.689434 | +0.005381 |
| 3 | golem | 4 | 295fcc8136e9 | 60 / 9 | evaluation_limit | 0.739716 | +0.000000 | 0.684053 | +0.000000 |
| 4 | rust | 21 | 6c9ebc4ca1ae | 60 / 9 | evaluation_limit | 0.753628 | +0.013912 | 0.687233 | +0.003180 |
| 4 | golem | 16 | 11b572e2894e | 60 / 9 | evaluation_limit | 0.751227 | +0.011512 | 0.692413 | +0.008360 |
| 5 | rust | 55 | 58d456684860 | 60 / 9 | evaluation_limit | 0.751227 | +0.011512 | 0.692413 | +0.008360 |
| 5 | golem | 22 | e88fb44c1a35 | 60 / 9 | evaluation_limit | 0.747143 | +0.007428 | 0.680764 | -0.003289 |
| 6 | rust | 34 | 5707fe1dff31 | 60 / 9 | evaluation_limit | 0.753628 | +0.013912 | 0.687233 | +0.003180 |
| 6 | golem | 24 | bcd178364b8a | 60 / 9 | evaluation_limit | 0.747263 | +0.007547 | 0.680764 | -0.003289 |
| 7 | rust | 4 | 295fcc8136e9 | 60 / 9 | evaluation_limit | 0.739716 | +0.000000 | 0.684053 | +0.000000 |
| 7 | golem | 40 | 58bfa02a7951 | 60 / 9 | evaluation_limit | 0.747263 | +0.007547 | 0.680764 | -0.003289 |
| 8 | rust | 52 | 56543ce9b920 | 60 / 9 | evaluation_limit | 0.753628 | +0.013912 | 0.687233 | +0.003180 |
| 8 | golem | 14 | 11b572e2894e | 60 / 9 | evaluation_limit | 0.751227 | +0.011512 | 0.692413 | +0.008360 |
| 9 | rust | 58 | 70f6ab78332d | 60 / 9 | evaluation_limit | 0.753628 | +0.013912 | 0.687233 | +0.003180 |
| 9 | golem | 10 | bcd178364b8a | 60 / 9 | evaluation_limit | 0.747263 | +0.007547 | 0.680764 | -0.003289 |
| 10 | rust | 24 | 6c9ebc4ca1ae | 60 / 9 | evaluation_limit | 0.753628 | +0.013912 | 0.687233 | +0.003180 |
| 10 | golem | 33 | 19ba33a780ba | 60 / 9 | evaluation_limit | 0.751227 | +0.011512 | 0.692413 | +0.008360 |

## Paired held-out result

Eligible 60-attempt pairs **10 / 10**. Distinct validation-winning graphs **14** across all runs.

| Driver | Validation W / T / L / unavailable | Test W / T / L / unavailable | Paired mean test gain | 95% bootstrap interval |
| --- | --- | --- | ---: | --- |
| rust | 9 / 1 / 0 / 0 | 9 / 1 / 0 / 0 | +0.004338 | -0.010200 to +0.019241 |
| golem | 8 / 2 / 0 / 0 | 4 / 2 / 4 / 0 | +0.001510 | -0.006782 to +0.009287 |

Intervals use 2,000 class-stratified test-row bootstrap replicates, seed 104729. Every graph and seed uses the same rows within a replicate. The intervals describe held-out row uncertainty conditional on this split and these winners.

## Shared attempt checkpoints

F1 and elapsed time are means across the seed pairs that reached the checkpoint. Time ends when all results in the prefix were available.

| Attempts | Seed pairs | Rust best F1 | GOLEM best F1 | Rust elapsed s | GOLEM elapsed s |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 6 | 10 | 0.739716 | 0.739716 | 1.305067 | 1.724884 |
| 12 | 10 | 0.741471 | 0.741225 | 1.580359 | 2.475848 |
| 24 | 10 | 0.744522 | 0.743516 | 2.228803 | 4.012778 |
| 36 | 10 | 0.747112 | 0.746573 | 2.956862 | 5.545869 |
| 48 | 10 | 0.748456 | 0.747567 | 3.686440 | 7.076101 |
| 60 | 10 | 0.750712 | 0.747567 | 4.427221 | 8.602663 |

## Work and policy

| Driver | Attempts | Successes | Failures | Reused scores | Rejections | Node fits | Distinct evaluated graphs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rust | 600 | 600 | 0 | 375 | 0 | 2163 | 145 |
| golem | 600 | 600 | 0 | 0 | 0 | 1958 | 166 |

Mean seconds per run, with each driver executed serially under the common CPU settings.

| Driver | Startup | Search | Evolution | FEDOT fit | FEDOT score | Exchange | Evaluator other | Dispatcher other |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rust | 3.179372 | 4.427228 | 0.000483 | 2.618322 | 0.718097 | 0.022060 | 1.068266 | 0.000000 |
| golem | 3.149774 | 8.608489 | 0.054768 | 2.168987 | 0.749436 | 0.000000 | 1.028352 | 4.602983 |

- **rust** two-way tournament sampled from the current population, uniform available family and destination, retain best individuals across parents and offspring.
- **golem** native GOLEM tournament selection (passes through when all parents are requested), uniform available family and destination, fixed mutation probability 1, generational replacement, no crossover or elitism, deduplication by individual UID, sequential cleanup and GC. The native GOLEM proportional controller retries toward 90% valid offspring, with a population limit of six.

### Novel offspring

- **rust deeper linear** seed 1, individual 10, parent 4, edit insertion, graph 523dcb351c9f06f1e7b9096830b7971077ea16a11fc7a65e5debb7e685a885e2.
- **rust branching** seed 1, individual 6, parent 3, edit branch, graph 3f9ce47e557c5341c777d23626222301504dfecd56d9e52201419466cde9b767.
- **golem deeper linear** seed 1, individual 32, parent 26, edit insertion, graph 369482c8af03c361e5d116c297dad2e435dd005ab057c0a4681f5c36baf21763.
- **golem branching** seed 1, individual 11, parent 5, edit replacement, graph 4fc455d6be47ca3dd7023d1c72846c6647393f6275f3d862090e1f8490532ffa.

## Sealed test scoring

| Graph | Refit s | Prediction s | Metric s | Node fits | Test F1 | Outcome |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 11b572e2894e | 1.107973 | 0.009336 | 0.001684 | 4 | 0.692413 | scored |
| 19ba33a780ba | 0.059625 | 0.009159 | 0.000952 | 5 | 0.692413 | scored |
| 295fcc8136e9 | 0.064230 | 0.007974 | 0.000984 | 3 | 0.684053 | scored |
| 2da7d31e9942 | 0.082239 | 0.009228 | 0.000922 | 5 | 0.689434 | scored |
| 56543ce9b920 | 0.064714 | 0.008855 | 0.000874 | 5 | 0.687233 | scored |
| 5707fe1dff31 | 0.079654 | 0.015847 | 0.000879 | 6 | 0.687233 | scored |
| 58bfa02a7951 | 0.057975 | 0.009049 | 0.000905 | 5 | 0.680764 | scored |
| 58d456684860 | 0.055162 | 0.009104 | 0.000873 | 5 | 0.692413 | scored |
| 6c9ebc4ca1ae | 0.075134 | 0.015927 | 0.000877 | 4 | 0.687233 | scored |
| 70f6ab78332d | 0.079198 | 0.016334 | 0.000945 | 6 | 0.687233 | scored |
| 862499aefce5 | 0.076685 | 0.015735 | 0.000879 | 5 | 0.687233 | scored |
| b047cc0b7e77 | 0.082799 | 0.009613 | 0.000878 | 6 | 0.689434 | scored |
| bcd178364b8a | 0.052693 | 0.008544 | 0.000858 | 4 | 0.680764 | scored |
| e88fb44c1a35 | 0.085575 | 0.009655 | 0.000852 | 6 | 0.680764 | scored |

Selection receipt e44c87acf29e49e8b03b9464d4397ae2c590d1a0f3d93e195d694946291f2b54. The [test record](test-results.json) preserves the refit, feature access, prediction and label access timestamps. [Raw runs](runs) preserve per-individual timings, lineage, fitness and errors.
