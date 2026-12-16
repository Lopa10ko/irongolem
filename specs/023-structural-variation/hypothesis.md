# Spec 023 · Cost of editing private graphs

Reusing private DAG copies, editing small reverse edge lists in place
and avoiding repeated donor copies should reduce full-search time and
peak memory. Test this separately for structural mutation, active
subtree crossover and their combination. A change in one metric does
not imply a change in the other.

Use a fresh [Spec 022](../022-allocation-reuse/) release with the same
[workload](spec.md#agreed-timing-protocol) and [runner](../../benchmarks/023-structural-variation/run.py) as 023.
For each workload check the median paired time ratio above one and
median paired peak RSS saving above zero. Publish the distributions
and unfavorable settings. Five matched seeds per setting give local
descriptive evidence. Backends reuse the same seeds.
