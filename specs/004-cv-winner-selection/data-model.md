# Cross-validation benchmark records

| Record | Required data and validation |
| --- | --- |
| Dataset pin | Dataset ID `har` or `students`, source and archive/member SHA-256, feature recipe and label mapping, fold file and digest. Verify both source and assignments before fitting. |
| Frozen fold assignments | Exactly five nonempty, ordered validation lists of sorted, unique source row IDs, plus the sorted test IDs. Validation lists partition development. Training for fold `k` is the union of the other four lists. Every class is present in every training and scoring set. HAR subject IDs stay within one validation list or the test partition. |
| Fit slot | Key `(individual_id, fold)`, where fold is 0–4. Status `scored`, `failed`, `skipped`, or `interrupted`. `root_fit_invoked` is boolean or null for unknown work after interruption. Successful slots carry ordered labels and row fingerprints. Each submitted individual has five slots and at most one root invocation per slot. |
| Individual outcome | Contiguous ID, admitted graph ID and graph, lineage, five fit slots, and pooled negative weighted F1 or an error. A finite score requires five successful folds and exact development row coverage. |
| Terminal run | Dataset and driver identity, seed 1–10, manifest with workload fingerprints, clock and resource settings, counts and lineage history, and winner or terminal outcome. Maximum 60 submissions and nine steps. The suite expects exactly 40 terminal runs. |
| Frozen selection | One suite receipt binding both datasets, catalogue, folds, source and partition fingerprints, every raw run digest, each dataset's shared starter or reason it is unavailable, and all frozen winner IDs or terminal outcomes. |
| Held-out outcome | Dataset and frozen graph ID, refit outcome, original test row IDs, saved predictions or error, weighted F1 where available, and phase times. For HAR, test subject groups accompany scoring metadata. |
| Paired comparison | Each scheduled seed pair, its fit and score eligibility, per-driver differences to the frozen starter and shared checkpoints. A complete dataset endpoint has ten eligible pairs. The report records the four prespecified bootstrap lower bounds and the reliability decision. |

Search reads development features, development labels, fold metadata
and the catalogue. Test features and labels are separate files. The
scorer verifies the suite receipt, refits using only development, reads
test features, persists predictions, then opens test labels. Store the
source subject ID for each HAR test row alongside its label for resampling.
