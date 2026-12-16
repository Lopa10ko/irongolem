# Research evidence and source selection

Spec 010's saved terminal windows contained 18,228 repeated
earlier-restart evaluations on MovementAAL and 10,171 on UJI. The
fold predictions and fitness matched for every repeat. The next
experiment changes when a completed evaluation is reused while keeping
the graph search and finalist rules fixed.
Prior search evidence (`benchmarks/results/fedot-blocked-promotions/checks/search-through-10.json`)

| Dataset | Rows and features | Effective groups | Search / reserve / holdout rows |
| --- | ---: | ---: | ---: |
| Parkinson replicated acoustic features | 240 × 44 | 80 subjects | 144 / 48 / 48 |
| Anuran Calls MFCCs | 762 × 22 | 50 specimens | 481 / 137 / 144 |

Parkinson's target is supplied status with recordings grouped by subject.
Anuran's target is family for the two families with enough specimens to
support every role and fold. The sampler retains up to 16 evenly spaced
syllables per specimen. The encodings omit group and target columns.
Assignment merges exact predictor duplicates before class-stratified
group ordering. All five search folds and both outside partitions
contain both classes. Each source archive, selected member, encoding
and assignment has a saved content fingerprint.
[Parkinson source](https://archive.ics.uci.edu/dataset/489/parkinson+dataset+with+replicated+acoustic+features) ·
[Anuran source](https://archive.ics.uci.edu/dataset/406/anuran+calls+mfccs) ·
[Source pins](../../benchmarks/011-cross-restart-cache/data/sources.json)
