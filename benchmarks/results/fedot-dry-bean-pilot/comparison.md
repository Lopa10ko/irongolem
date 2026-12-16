# Pinned UCI Dry Bean classification comparison

The three seeds use the same host, source pins, split assignments, model settings and CPU limits.
Rust seed 1 reproduced the normalized sequence, fitness, counts and winner.

The frozen split contains 8,125 train, 2,709 validation, 2,709 test rows.
The verification checks split creation, search start, winner selection and test-file opening in that order.
[Dataset source](https://doi.org/10.24432/C50S4B)

| Run | Stop | Steps | Attempts | Success | Failed | Reused | Fits started | Fits completed | Winner | Validation F1 | Test F1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| [rust-1](rust-1.json) | evaluation_limit | 5 | 12 | 12 | 0 | 8 | 12 | 12 | scaling → logit | 0.927449 | 0.919290 |
| [rust-2](rust-2.json) | evaluation_limit | 5 | 12 | 12 | 0 | 9 | 12 | 12 | scaling → logit | 0.927449 | 0.919290 |
| [rust-3](rust-3.json) | evaluation_limit | 5 | 12 | 12 | 0 | 9 | 12 | 12 | scaling → logit | 0.927449 | 0.919290 |
| [golem-1](golem-1.json) | evaluation_limit | 5 | 12 | 12 | 0 | 0 | 12 | 12 | scaling → logit | 0.927449 | 0.919290 |
| [golem-2](golem-2.json) | evaluation_limit | 5 | 12 | 12 | 0 | 0 | 12 | 12 | scaling → logit | 0.927449 | 0.919290 |
| [golem-3](golem-3.json) | evaluation_limit | 5 | 12 | 12 | 0 | 0 | 12 | 12 | scaling → logit | 0.927449 | 0.919290 |
| [rust-1-repeat](rust-1-repeat.json) | evaluation_limit | 5 | 12 | 12 | 0 | 8 | 12 | 12 | scaling → logit | 0.927449 | 0.919290 |

## Time in seconds

| Run | Startup | Search | Evolution | Request exchange | FEDOT fit | FEDOT score | Other evaluation | Other dispatch | Other search | Unclassified exchange | Final fit | Final score | Final total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rust-1 | 15.202417 | 5.347316 | 0.000233 | 0.028214 | 3.049836 | 0.967758 | 1.301275 | 0.000000 | 0.000000 | 0.000000 | 0.131153 | 0.014833 | 0.149876 |
| rust-2 | 13.999998 | 3.653136 | 0.000241 | 0.027863 | 2.098647 | 0.504734 | 1.021650 | 0.000000 | 0.000000 | 0.000000 | 0.131619 | 0.014593 | 0.150205 |
| rust-3 | 13.900808 | 3.090151 | 0.000494 | 0.027705 | 1.745549 | 0.331941 | 0.984463 | 0.000000 | 0.000000 | 0.000000 | 0.134485 | 0.015276 | 0.153865 |
| golem-1 | 14.108164 | 5.010608 | 0.028192 | 0.000000 | 2.261097 | 0.589523 | 1.249649 | 0.877908 | 0.004239 | 0.000000 | 0.132436 | 0.014982 | 0.149068 |
| golem-2 | 13.682083 | 4.526262 | 0.028762 | 0.000000 | 2.058472 | 0.499151 | 1.051622 | 0.884579 | 0.003676 | 0.000000 | 0.138374 | 0.016058 | 0.156125 |
| golem-3 | 13.717406 | 5.176348 | 0.027393 | 0.000000 | 2.575550 | 0.759672 | 0.928743 | 0.881175 | 0.003815 | 0.000000 | 0.133185 | 0.014010 | 0.148839 |
| rust-1-repeat | 13.624540 | 4.848415 | 0.000236 | 0.027204 | 2.965194 | 0.932375 | 0.923408 | 0.000000 | 0.000000 | 0.000000 | 0.131954 | 0.013816 | 0.149720 |

## Search policies and fit counts

- **rust** tournament selection, single operation replacement, retain best individuals across parents and offspring.
- **golem** native GOLEM tournament selection, single operation replacement, generational inheritance, no crossover or elitism, deduplication by individual UID, sequential cleanup and GC.
- Seed 1 fit counts match. Rust started 12 and completed 12. GOLEM started 12 and completed 12.
- Seed 2 fit counts match. Rust started 12 and completed 12. GOLEM started 12 and completed 12.
- Seed 3 fit counts match. Rust started 12 and completed 12. GOLEM started 12 and completed 12.

The timings describe the configured search paths. The search policies and in-process versus pipe exchange affect the work each driver performs.

## Best validation F1 by attempt and elapsed search time

### rust-1

| Attempt | Elapsed seconds | Best validation F1 |
| ---: | ---: | ---: |
| 1 | 1.892128 | 0.927449 |
| 2 | 1.892128 | 0.927449 |
| 3 | 2.698971 | 0.927449 |
| 4 | 2.698971 | 0.927449 |
| 5 | 3.494043 | 0.927449 |
| 6 | 3.494043 | 0.927449 |
| 7 | 4.019868 | 0.927449 |
| 8 | 4.019868 | 0.927449 |
| 9 | 4.822085 | 0.927449 |
| 10 | 4.822085 | 0.927449 |
| 11 | 5.347314 | 0.927449 |
| 12 | 5.347314 | 0.927449 |

### rust-2

| Attempt | Elapsed seconds | Best validation F1 |
| ---: | ---: | ---: |
| 1 | 1.545793 | 0.927449 |
| 2 | 1.545793 | 0.927449 |
| 3 | 2.076965 | 0.927449 |
| 4 | 2.076965 | 0.927449 |
| 5 | 2.338647 | 0.927449 |
| 6 | 2.338647 | 0.927449 |
| 7 | 2.600915 | 0.927449 |
| 8 | 2.600915 | 0.927449 |
| 9 | 3.127648 | 0.927449 |
| 10 | 3.127648 | 0.927449 |
| 11 | 3.653133 | 0.927449 |
| 12 | 3.653133 | 0.927449 |

### rust-3

| Attempt | Elapsed seconds | Best validation F1 |
| ---: | ---: | ---: |
| 1 | 1.506610 | 0.927449 |
| 2 | 1.506610 | 0.927449 |
| 3 | 2.036627 | 0.927449 |
| 4 | 2.036627 | 0.927449 |
| 5 | 2.303534 | 0.927449 |
| 6 | 2.303534 | 0.927449 |
| 7 | 2.568149 | 0.927449 |
| 8 | 2.568149 | 0.927449 |
| 9 | 2.829880 | 0.927449 |
| 10 | 2.829880 | 0.927449 |
| 11 | 3.090148 | 0.927449 |
| 12 | 3.090148 | 0.927449 |

### golem-1

| Attempt | Elapsed seconds | Best validation F1 |
| ---: | ---: | ---: |
| 1 | 1.934089 | 0.927449 |
| 2 | 1.934089 | 0.927449 |
| 3 | 2.349651 | 0.927449 |
| 4 | 2.349651 | 0.927449 |
| 5 | 2.764178 | 0.927449 |
| 6 | 2.764178 | 0.927449 |
| 7 | 3.429526 | 0.927449 |
| 8 | 3.429526 | 0.927449 |
| 9 | 4.076960 | 0.927449 |
| 10 | 4.076960 | 0.927449 |
| 11 | 5.004938 | 0.927449 |
| 12 | 5.004938 | 0.927449 |

### golem-2

| Attempt | Elapsed seconds | Best validation F1 |
| ---: | ---: | ---: |
| 1 | 1.710168 | 0.927449 |
| 2 | 1.710168 | 0.927449 |
| 3 | 2.114432 | 0.927449 |
| 4 | 2.114432 | 0.927449 |
| 5 | 2.762764 | 0.927449 |
| 6 | 2.762764 | 0.927449 |
| 7 | 3.170269 | 0.927449 |
| 8 | 3.170269 | 0.927449 |
| 9 | 4.099413 | 0.927449 |
| 10 | 4.099413 | 0.927449 |
| 11 | 4.520214 | 0.927449 |
| 12 | 4.520214 | 0.927449 |

### golem-3

| Attempt | Elapsed seconds | Best validation F1 |
| ---: | ---: | ---: |
| 1 | 1.594564 | 0.927449 |
| 2 | 1.594564 | 0.927449 |
| 3 | 2.516621 | 0.927449 |
| 4 | 2.516621 | 0.927449 |
| 5 | 3.164457 | 0.927449 |
| 6 | 3.164457 | 0.927449 |
| 7 | 3.847494 | 0.927449 |
| 8 | 3.847494 | 0.927449 |
| 9 | 4.503441 | 0.927449 |
| 10 | 4.503441 | 0.927449 |
| 11 | 5.170518 | 0.927449 |
| 12 | 5.170518 | 0.927449 |

### rust-1-repeat

| Attempt | Elapsed seconds | Best validation F1 |
| ---: | ---: | ---: |
| 1 | 1.441329 | 0.927449 |
| 2 | 1.441329 | 0.927449 |
| 3 | 2.227358 | 0.927449 |
| 4 | 2.227358 | 0.927449 |
| 5 | 3.012603 | 0.927449 |
| 6 | 3.012603 | 0.927449 |
| 7 | 3.532375 | 0.927449 |
| 8 | 3.532375 | 0.927449 |
| 9 | 4.321755 | 0.927449 |
| 10 | 4.321755 | 0.927449 |
| 11 | 4.848412 | 0.927449 |
| 12 | 4.848412 | 0.927449 |

