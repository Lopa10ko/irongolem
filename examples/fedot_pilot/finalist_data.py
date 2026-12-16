import io
from collections import Counter
from itertools import combinations
from pathlib import Path
from zipfile import ZipFile

from cv_data import (
    CATALOGUE_SHA256, CV_PROFILE, FINALIST_DATASETS as DATASETS, FINALIST_PIN_DIR as PIN_DIR,
    FINALIST_POLICY, FINALIST_SETTINGS, FINALIST_SOURCES_SHA256, checked_member,
    finalist_harness_sha256, load_pins, sha, validate_membership,
)
from frozen_data import digest, json_bytes, read_partition, write_sealed_split
from graph_catalogue import build_catalogue

PARTITIONS = ("search", "confirmation", "test")


def validate_assignment(assignment, targets, groups, n_classes):
    search, confirmation, test = [assignment[name] for name in PARTITIONS]
    partitions = (search, confirmation, test)
    if (any(not rows or rows != sorted(set(rows)) for rows in partitions)
            or sorted(search + confirmation + test) != list(range(len(targets)))):
        raise ValueError("Finalist partitions do not cover distinct source rows")
    folds = assignment["validation_folds"]
    pairs = validate_membership(folds, search, confirmation + test)
    classes = set(range(n_classes))
    for stage, parts in (("partition", partitions), ("validation fold", folds)):
        group_sets = [set(groups[rows]) for rows in parts]
        if len(set.union(*group_sets)) != sum(map(len, group_sets)):
            raise ValueError(f"A source group crosses a {stage}")
        if any(set(targets[rows]) != classes for rows in parts):
            raise ValueError(f"Missing class in finalist {stage}")
    if any(set(targets[fit]) != classes for fit, _ in pairs):
        raise ValueError("Missing class in finalist fitting fold")


def cmc_partitions(rows, targets, groups, rule):
    import numpy as np
    from sklearn.model_selection import StratifiedGroupKFold

    def split(ids, seed):
        ids = np.asarray(ids)
        splitter = StratifiedGroupKFold(n_splits=rule["n_splits"], shuffle=rule["shuffle"], random_state=seed)
        return [(ids[fit].tolist(), ids[score].tolist()) for fit, score in
                splitter.split(np.zeros((len(ids), 1)), targets[ids], groups[ids])]

    pool, test = split(rows, rule["holdout_seed"])[rule["holdout_fold"]]
    search, confirmation = split(pool, rule["confirmation_seed"])[rule["confirmation_fold"]]
    folds = [score for _, score in split(search, rule["search_folds_seed"])]
    return search, confirmation, test, folds


def vowel_partitions(rows, cells, groups, rule):
    roles = [int(row[rule["official_role_column"]]) for row in cells]
    test_code = rule["official_test_code"]
    test = [idx for idx in rows if roles[idx] == test_code]
    development = [idx for idx in rows if roles[idx] == 0]
    if (len(test) + len(development) != len(rows) or set(groups[test]) != set(range(8, 15))
            or set(groups[development]) != set(range(8))):
        raise ValueError("The official Deterding source boundary changed")
    reserved_speakers = set(rule["confirmation_speakers"])
    search = [idx for idx in development if groups[idx] not in reserved_speakers]
    confirmation = [idx for idx in development if groups[idx] in reserved_speakers]
    folds = [[idx for idx in search if groups[idx] in speakers]
             for speakers in rule["search_validation_speakers"]]
    return search, confirmation, test, folds


def read_source(source, dataset, pin):
    import numpy as np

    archive_bytes = source.read_bytes()
    if sha(archive_bytes) != pin["archive_sha256"]:
        raise ValueError(f"Unexpected {dataset} archive fingerprint")
    with ZipFile(io.BytesIO(archive_bytes)) as archive:
        checked = {name: checked_member(archive, name, expected)
                   for name, expected in pin["members_sha256"].items()}
    lines = checked[pin["record_member"]].decode("ascii").splitlines()
    cmc = dataset == "uci-cmc"
    cells = [line.split(",") if cmc else line.split() for line in lines]
    if (len(cells) != pin["source_row_count"]
            or any(len(row) != pin["class_column"] + 1 for row in cells)):
        raise ValueError(f"Unexpected source row or column count for {dataset}")
    rows = list(range(len(cells)))
    targets = np.asarray([pin["class_map"][row[pin["class_column"]]] for row in cells], dtype="<i8")
    feature_columns = pin["encoding"]["copy_columns_in_order"]
    vectors = [tuple(float(row[col]) for col in feature_columns) for row in cells]
    if cmc:
        encoding = pin["encoding"]["one_hot"]
        position = feature_columns.index(encoding["insert_after_column"]) + 1
        categories = encoding["categories"]
        occupations = [int(row[encoding["column"]]) for row in cells]
        if set(occupations) != set(categories):
            raise ValueError("Unexpected CMC occupation codes")
        vectors = [vector[:position] + tuple(int(category == value) for category in categories) + vector[position:]
                   for vector, value in zip(vectors, occupations, strict=True)]
    features = np.asarray(vectors, dtype="<f8")
    if features.shape != (len(rows), pin["encoded_predictors"]) or not np.isfinite(features).all():
        raise ValueError(f"Invalid source predictors for {dataset}")

    vector_ids = {}
    vector_groups = [vector_ids.setdefault(vector, idx) for idx, vector in enumerate(vectors)]
    duplicate_counts = Counter(vector_groups)
    # Count groups with conflicting targets, regardless of the number of different labels.
    labels_per_group = Counter(group for group, _ in set(zip(vector_groups, targets)))
    if (sum(count > 1 for count in duplicate_counts.values()) != pin["duplicate_predictor_groups"]
            or sum(count > 1 for count in labels_per_group.values()) != pin["duplicate_groups_with_conflicting_labels"]):
        raise ValueError(f"Unexpected predictor groups for {dataset}")
    rule = pin["split_rule"]
    if cmc:
        groups = np.asarray(vector_groups, dtype="<i8")
        parts = cmc_partitions(rows, targets, groups, rule)
    else:
        groups = np.asarray([int(row[rule["speaker_column"]]) for row in cells], dtype="<i8")
        parts = vowel_partitions(rows, cells, groups, rule)
    assignment = {"version": 1, "dataset": dataset, **dict(zip((*PARTITIONS, "validation_folds"), parts, strict=True))}
    return features, targets, groups, assignment


def checked_assignment(pins, source, dataset, pin):
    features, targets, groups, assignment = read_source(source, dataset, pin)
    class_count = len(set(pin["class_map"].values()))
    validate_assignment(assignment, targets, groups, class_count)
    folds = assignment["validation_folds"]
    if ({name: len(assignment[name]) for name in PARTITIONS} | {"validation_folds": list(map(len, folds))}
            != pin["partition_sizes"]):
        raise ValueError(f"The {dataset} split sizes changed")
    counts = {name: len(set(groups[assignment[name]])) for name in PARTITIONS}
    if counts | {"validation_folds": [len(set(groups[rows])) for rows in folds]} != pin["group_counts"]:
        raise ValueError(f"The {dataset} split groups changed")
    roles = {name: assignment[name] for name in PARTITIONS}
    roles.update({f"fold_{index}": rows for index, rows in enumerate(folds)})
    if {name: dict(Counter(map(str, targets[rows]))) for name, rows in roles.items()} != pin["class_counts"]:
        raise ValueError(f"The {dataset} split class counts changed")
    payload = (pins / pin["splits_file"]).read_bytes()
    if sha(payload) != pin["splits_sha256"] or payload != json_bytes(assignment) + b"\n":
        raise ValueError(f"The {dataset} source rows differ from the finalized split pins")
    return assignment, payload, features, targets, groups


def prepare_suite(source_dir, pins, suite, rust_binary, reserve_root, holdout_root):
    from sklearn import __version__

    if __version__ != "1.6.1":
        raise ValueError("Finalist assignments require scikit-learn 1.6.1")
    source_dir, pins, suite, reserve, holdout = (
        Path(path).resolve() for path in (source_dir, pins, suite, reserve_root, holdout_root)
    )
    if any(a.is_relative_to(b) or b.is_relative_to(a)
           for a, b in combinations((source_dir, suite, reserve, holdout), 2)):
        raise ValueError("Source, suite, reserve and holdout roots must be separate")
    for output in (suite, reserve, holdout):
        if output.exists() and (not output.is_dir() or any(output.iterdir())):
            raise ValueError("Choose fresh output, reserve and holdout roots")
    if digest(pins / "sources.json") != FINALIST_SOURCES_SHA256:
        raise ValueError("Finalist source pins changed")
    loaded = load_pins(pins)
    staged = {dataset: checked_assignment(pins, source_dir / f"{dataset}.zip", dataset, loaded[dataset])
              for dataset in DATASETS}
    catalogue = json_bytes(build_catalogue()) + b"\n"
    if sha(catalogue) != CATALOGUE_SHA256:
        raise ValueError("The finalist graph catalogue differs from the pins")
    policy = json_bytes({**FINALIST_POLICY, "rust_binary_sha256": digest(rust_binary),
                         "harness_sha256": finalist_harness_sha256()}) + b"\n"
    suite.mkdir(parents=True, exist_ok=True)
    with (suite / "graph-catalogue.json").open("xb") as output:
        output.write(catalogue)
    for dataset, (assignment, folds, features, targets, groups) in staged.items():
        pin = loaded[dataset]
        path = write_sealed_split(suite / dataset, features, targets, {
            "development": assignment["search"], "confirmation": assignment["confirmation"],
            "test": assignment["test"],
        }, {
            "dataset": pin["title"], "dataset_id": dataset, "profile": CV_PROFILE,
            "source": pin["reference"], "license": pin["license"], "scikit_learn": __version__,
            "dataset_sha256": pin["archive_sha256"], "folds_sha256": sha(folds),
            "n_rows": len(targets), "n_classes": len(set(targets)), "n_features": features.shape[1],
            "policy_sha256": sha(policy), **FINALIST_SETTINGS,
        }, groups=groups, reserve=reserve / dataset, holdout=holdout / dataset)
        path.with_name("folds.json").write_bytes(folds)
        path.with_suffix(".sha256").write_text(digest(path) + "\n")
    with (suite / "policy.json").open("xb") as output:
        output.write(policy)


def open_confirmation(root, manifest):
    dataset = manifest["dataset_id"]
    if not isinstance(dataset, str) or not dataset or dataset in (".", "..") or Path(dataset).name != dataset:
        raise ValueError("Invalid confirmation dataset ID")
    path = Path(root) / dataset / "confirmation.npz"
    return read_partition(path, "confirmation", manifest["partition_sha256"]["confirmation"],
                          manifest["splits"]["confirmation"], manifest["n_features"])
