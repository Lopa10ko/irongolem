# Pinned Wine classification comparison

The three seeds use the same host, source pins, split assignments, model settings and CPU limits.
Rust seed 1 reproduced the normalized sequence, fitness, counts and winner.

| Run | Stop | Steps | Attempts | Success | Failed | Reused | Fits started | Fits completed | Validation F1 | Test F1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [rust-1](rust-1.json) | evaluation_limit | 5 | 12 | 12 | 0 | 8 | 12 | 12 | 1.000000 | 1.000000 |
| [rust-2](rust-2.json) | evaluation_limit | 5 | 12 | 12 | 0 | 9 | 12 | 12 | 1.000000 | 1.000000 |
| [rust-3](rust-3.json) | evaluation_limit | 5 | 12 | 12 | 0 | 9 | 12 | 12 | 1.000000 | 1.000000 |
| [golem-1](golem-1.json) | evaluation_limit | 5 | 12 | 12 | 0 | 0 | 12 | 12 | 1.000000 | 1.000000 |
| [golem-2](golem-2.json) | evaluation_limit | 5 | 12 | 12 | 0 | 0 | 12 | 12 | 1.000000 | 1.000000 |
| [golem-3](golem-3.json) | evaluation_limit | 5 | 12 | 12 | 0 | 0 | 12 | 12 | 1.000000 | 1.000000 |
| [rust-1-repeat](rust-1-repeat.json) | evaluation_limit | 5 | 12 | 12 | 0 | 8 | 12 | 12 | 1.000000 | 1.000000 |

## Time in seconds

| Run | Startup | Search | Evolution | Request exchange | FEDOT fit | FEDOT score | Other evaluation | Other dispatch | Other search | Unclassified exchange | Final fit | Final score | Final total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rust-1 | 14.365487 | 1.423746 | 0.000198 | 0.001161 | 0.080529 | 0.074633 | 1.267226 | 0.000000 | 0.000000 | 0.000000 | 0.006547 | 0.004221 | 0.011564 |
| rust-2 | 13.910004 | 1.348835 | 0.000179 | 0.001157 | 0.076139 | 0.060815 | 1.210545 | 0.000000 | 0.000000 | 0.000000 | 0.006854 | 0.004291 | 0.012013 |
| rust-3 | 14.205546 | 1.476686 | 0.000357 | 0.001335 | 0.118694 | 0.083211 | 1.273089 | 0.000000 | 0.000000 | 0.000000 | 0.007827 | 0.004666 | 0.013420 |
| golem-1 | 14.135463 | 2.306625 | 0.028210 | 0.000000 | 0.088656 | 0.075371 | 1.202729 | 0.908280 | 0.003379 | 0.000000 | 0.008897 | 0.006113 | 0.015872 |
| golem-2 | 13.746057 | 2.116976 | 0.027167 | 0.000000 | 0.087279 | 0.060012 | 1.042324 | 0.896719 | 0.003475 | 0.000000 | 0.007362 | 0.004544 | 0.012699 |
| golem-3 | 13.646443 | 1.979236 | 0.025964 | 0.000000 | 0.083447 | 0.062324 | 0.895120 | 0.908798 | 0.003584 | 0.000000 | 0.007302 | 0.004439 | 0.012534 |
| rust-1-repeat | 14.620835 | 1.481927 | 0.000203 | 0.001266 | 0.091358 | 0.079480 | 1.309620 | 0.000000 | 0.000000 | 0.000000 | 0.007700 | 0.004931 | 0.013753 |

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
| 1 | 1.308631 | 0.972263 |
| 2 | 1.308631 | 0.972369 |
| 3 | 1.332469 | 1.000000 |
| 4 | 1.332469 | 1.000000 |
| 5 | 1.355713 | 1.000000 |
| 6 | 1.355713 | 1.000000 |
| 7 | 1.379004 | 1.000000 |
| 8 | 1.379004 | 1.000000 |
| 9 | 1.401283 | 1.000000 |
| 10 | 1.401283 | 1.000000 |
| 11 | 1.423744 | 1.000000 |
| 12 | 1.423744 | 1.000000 |

### rust-2

| Attempt | Elapsed seconds | Best validation F1 |
| ---: | ---: | ---: |
| 1 | 1.230625 | 0.972263 |
| 2 | 1.230625 | 0.972369 |
| 3 | 1.255116 | 1.000000 |
| 4 | 1.255116 | 1.000000 |
| 5 | 1.278638 | 1.000000 |
| 6 | 1.278638 | 1.000000 |
| 7 | 1.301837 | 1.000000 |
| 8 | 1.301837 | 1.000000 |
| 9 | 1.325115 | 1.000000 |
| 10 | 1.325115 | 1.000000 |
| 11 | 1.348832 | 1.000000 |
| 12 | 1.348832 | 1.000000 |

### rust-3

| Attempt | Elapsed seconds | Best validation F1 |
| ---: | ---: | ---: |
| 1 | 1.304429 | 0.972263 |
| 2 | 1.304429 | 0.972369 |
| 3 | 1.330206 | 1.000000 |
| 4 | 1.330206 | 1.000000 |
| 5 | 1.389826 | 1.000000 |
| 6 | 1.389826 | 1.000000 |
| 7 | 1.423205 | 1.000000 |
| 8 | 1.423205 | 1.000000 |
| 9 | 1.450746 | 1.000000 |
| 10 | 1.450746 | 1.000000 |
| 11 | 1.476684 | 1.000000 |
| 12 | 1.476684 | 1.000000 |

### golem-1

| Attempt | Elapsed seconds | Best validation F1 |
| ---: | ---: | ---: |
| 1 | 1.371420 | 0.972263 |
| 2 | 1.371420 | 0.972369 |
| 3 | 1.539972 | 1.000000 |
| 4 | 1.539972 | 1.000000 |
| 5 | 1.712491 | 1.000000 |
| 6 | 1.712491 | 1.000000 |
| 7 | 1.946951 | 1.000000 |
| 8 | 1.946951 | 1.000000 |
| 9 | 2.124815 | 1.000000 |
| 10 | 2.124815 | 1.000000 |
| 11 | 2.300738 | 1.000000 |
| 12 | 2.300738 | 1.000000 |

### golem-2

| Attempt | Elapsed seconds | Best validation F1 |
| ---: | ---: | ---: |
| 1 | 1.222927 | 0.972263 |
| 2 | 1.222927 | 0.972369 |
| 3 | 1.399436 | 1.000000 |
| 4 | 1.399436 | 1.000000 |
| 5 | 1.579823 | 1.000000 |
| 6 | 1.579823 | 1.000000 |
| 7 | 1.760081 | 1.000000 |
| 8 | 1.760081 | 1.000000 |
| 9 | 1.932546 | 1.000000 |
| 10 | 1.932546 | 1.000000 |
| 11 | 2.111182 | 1.000000 |
| 12 | 2.111182 | 1.000000 |

### golem-3

| Attempt | Elapsed seconds | Best validation F1 |
| ---: | ---: | ---: |
| 1 | 1.062814 | 0.972263 |
| 2 | 1.062814 | 0.972369 |
| 3 | 1.245008 | 0.972369 |
| 4 | 1.245008 | 0.972369 |
| 5 | 1.452033 | 0.972369 |
| 6 | 1.452033 | 0.972369 |
| 7 | 1.628238 | 1.000000 |
| 8 | 1.628238 | 1.000000 |
| 9 | 1.800725 | 1.000000 |
| 10 | 1.800725 | 1.000000 |
| 11 | 1.973406 | 1.000000 |
| 12 | 1.973406 | 1.000000 |

### rust-1-repeat

| Attempt | Elapsed seconds | Best validation F1 |
| ---: | ---: | ---: |
| 1 | 1.354171 | 0.972263 |
| 2 | 1.354171 | 0.972369 |
| 3 | 1.382232 | 1.000000 |
| 4 | 1.382232 | 1.000000 |
| 5 | 1.408106 | 1.000000 |
| 6 | 1.408106 | 1.000000 |
| 7 | 1.432591 | 1.000000 |
| 8 | 1.432591 | 1.000000 |
| 9 | 1.457011 | 1.000000 |
| 10 | 1.457011 | 1.000000 |
| 11 | 1.481923 | 1.000000 |
| 12 | 1.481923 | 1.000000 |

