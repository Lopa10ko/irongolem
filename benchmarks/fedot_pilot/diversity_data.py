import csv
import io
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from cv_data import (
    CATALOGUE_SHA256, CV_PROFILE, DIVERSITY_POLICY, DIVERSITY_SETTINGS,
    checked_member, finalist_harness_sha256, load_pins, sha,
)
from finalist_data import PARTITIONS, validate_assignment
from frozen_data import digest, json_bytes, write_sealed_split
from graph_catalogue import build_catalogue


def effective_groups(vectors, groups):
    parents = {group: group for group in groups}
    owners = {}

    def root(group):
        while group != parents[group]:
            group = parents[group]
        return group

    for vector, group in zip(vectors, groups, strict=True):
        left, right = root(owners.setdefault(vector, group)), root(group)
        parents[max(left, right)] = min(left, right)
    return [root(group) for group in groups]


def emg_samples(payload, exclusions, scale):
    header, _, body = payload.partition(b"\n")
    rows = body.splitlines()
    expected = [b"time", *(f"channel{i}".encode() for i in range(1, 9)), b"class"]
    if header.split() != expected or not rows:
        raise ValueError("Unexpected EMG header or sample count")
    source_rows = len(rows)
    if exclusions:
        if exclusions != [len(rows) - 1] or len(rows[-1].split()) != len(expected) - 1:
            raise ValueError("Unexpected excluded EMG sample")
        rows.pop()
    if not rows:
        raise ValueError("Missing complete EMG samples")
    data = np.loadtxt(io.BytesIO(b"\n".join(rows)), comments=None, ndmin=2)
    if data.shape != (len(rows), len(expected)) or not np.isfinite(data).all():
        raise ValueError("Unexpected EMG sample shape or nonfinite value")
    times, labels = data[:, 0], data[:, -1]
    if (not np.equal(times, np.floor(times)).all() or np.any(np.diff(times) < 0)
            or not np.isin(labels, range(8)).all()):
        raise ValueError("Invalid EMG timestamp or class")
    channels = data[:, 1:9]
    samples = np.rint(channels * scale)
    if not np.array_equal(samples / scale, channels):
        raise ValueError("EMG amplitude is outside the pinned integer scale")
    return samples.astype(np.int64), labels.astype(np.int64), source_rows


def emg_windows(labels, size, limit, class_map):
    starts = defaultdict(list)
    boundaries = np.r_[0, np.flatnonzero(labels[1:] != labels[:-1]) + 1, len(labels)]
    for start, end in zip(boundaries[:-1], boundaries[1:], strict=True):
        if str(labels[start]) in class_map:
            starts[class_map[str(labels[start])]].extend(range(start, end - size + 1, size))
    selected = []
    for label, offsets in starts.items():
        count = min(limit, len(offsets))
        for index in range(count):
            position = index * (len(offsets) - 1) // max(1, count - 1)
            selected.append((offsets[position], label))
    return sorted(selected)


def read_emg(payload, pin):
    vectors, labels, groups, lineage = [], [], [], []
    source_rows = 0
    with ZipFile(io.BytesIO(payload)) as archive:
        members = sorted(name for name in archive.namelist() if "_raw_data_" in name)
        if len(members) != pin["raw_recordings"] or members != sorted(pin["members_sha256"]):
            raise ValueError("Unexpected EMG recording members")
        for member in members:
            recording = checked_member(archive, member, pin["members_sha256"][member])
            exclusions = pin["excluded_unlabelled_trailing_rows"].get(member, [])
            encoding = pin["encoding"]
            samples, source_labels, count = emg_samples(recording, exclusions, encoding["source_amplitude_multiplier"])
            source_rows += count
            participant = int(member.split("/")[1])
            size = encoding["sample_window_rows"]
            for offset, label in emg_windows(source_labels, size, encoding["max_windows_per_class_per_recording"],
                                             pin["class_map"]):
                sums = np.abs(samples[offset:offset + size]).sum(axis=0)
                vectors.append(tuple(map(int, sums)))
                labels.append(label)
                groups.append(participant)
                lineage.append((member, offset))
    effective = effective_groups(vectors, groups)
    if (source_rows != pin["raw_sample_rows"] or len(set(groups)) != pin["original_group_count"]
            or len(set(effective)) != pin["effective_group_count"]
            or sha(json_bytes(lineage) + b"\n") != pin["row_map_sha256"]
            or sha(json_bytes(list(zip(effective, labels, vectors, strict=True))) + b"\n")
            != pin["predictor_target_group_sha256"]):
        raise ValueError("EMG source rows, grouping or encoded predictors differ from the pins")
    order = sorted(set(effective), key=lambda group: (sha(f"uci-emg-gestures:groups:008:42:{group}".encode()), group))
    rule = pin["split_rule"]
    test_stop = rule["test_groups"]
    confirmation_stop = test_stop + rule["confirmation_groups"]
    search = order[confirmation_stop:]
    group_partitions = (search, order[test_stop:confirmation_stop], order[:test_stop])
    n_folds = rule["search_fold_count"]
    group_folds = [search[index::n_folds] for index in range(n_folds)]
    features = np.asarray(vectors, dtype="<f8") / size
    return features, labels, effective, group_partitions, group_folds


def read_mice(payload, pin):
    rows = csv.DictReader(io.StringIO(payload.decode("ascii"), newline=""))
    if len(rows.fieldnames or ()) != pin["source_column_count"]:
        raise ValueError("Unexpected mice source columns")
    encoding = pin["encoding"]
    vectors, labels, groups = [], [], []
    group_ids, group_labels = {}, {}
    replicates = defaultdict(list)
    by_label = defaultdict(list)
    for row_id, row in enumerate(rows):
        mouse, replicate = row[encoding["group_column"]].rsplit("_", 1)
        label = row[encoding["target_column"]]
        group = group_ids.setdefault(mouse, row_id)
        if row_id == group:
            by_label[label].append(mouse)
            group_labels[mouse] = label
        if label != group_labels[mouse]:
            raise ValueError("A mouse has several target labels")
        replicates[mouse].append(int(replicate))
        vectors.append(tuple(float(row[name]) for name in encoding["copy_columns_in_order"]))
        labels.append(pin["class_map"][label])
        groups.append(group)
    expected_replicates = list(range(1, pin["measurements_per_group"] + 1))
    if (any(sorted(values) != expected_replicates for values in replicates.values())
            or {label: len(mice) for label, mice in by_label.items()} != pin["source_group_counts_by_class"]):
        raise ValueError("Mice group labels or replicate counts differ from the pins")
    search, confirmation, test = [], [], []
    group_folds = [[] for _ in range(5)]
    salt = pin["split_rule"]["salt"]
    for label, mice in by_label.items():
        mice.sort(key=lambda mouse: (sha(f"{salt}:{label}:{mouse}".encode()), mouse))
        aside = min(2, (len(mice) - 5) // 2)
        test.extend(group_ids[mouse] for mouse in mice[:aside])
        confirmation.extend(group_ids[mouse] for mouse in mice[aside:2 * aside])
        for index, mouse in enumerate(mice[2 * aside:]):
            search.append(group_ids[mouse])
            group_folds[(pin["class_map"][label] + index) % 5].append(group_ids[mouse])
    return np.asarray(vectors, dtype="<f8"), labels, effective_groups(vectors, groups), (
        search, confirmation, test,
    ), group_folds


def checked_assignment(pins, source, dataset, pin):
    payload = source.read_bytes()
    if sha(payload) != pin["source_sha256"]:
        raise ValueError(f"Unexpected {dataset} source fingerprint")
    reader = {"uci-emg-gestures": read_emg, "uci-mice-protein-expression": read_mice}[dataset]
    features, labels, groups, group_parts, group_folds = reader(payload, pin)
    n_rows = pin["source_row_count"]
    if features.shape != (n_rows, pin["encoding"]["encoded_predictors"]) or not np.isfinite(features).all():
        raise ValueError(f"Unexpected {dataset} predictor shape or value")
    vector_counts = Counter(map(tuple, features))
    if sum(count > 1 for count in vector_counts.values()) != pin["duplicate_predictor_groups"]:
        raise ValueError(f"Unexpected exact duplicate {dataset} predictors")

    def rows_for(selected):
        selected = set(selected)
        return [index for index, group in enumerate(groups) if group in selected]

    parts = {name: rows_for(selected) for name, selected in zip(PARTITIONS, group_parts, strict=True)}
    folds = [rows_for(selected) for selected in group_folds]
    assignment = {"version": 1, "dataset": dataset, **parts, "validation_folds": folds}
    targets, groups = np.asarray(labels, dtype="<i8"), np.asarray(groups, dtype="<i8")
    validate_assignment(assignment, targets, groups, len(pin["class_map"]))
    if any(len(set(groups[parts[name]])) <= 2 for name in ("confirmation", "test")):
        raise ValueError(f"Too few independent {dataset} groups")
    sizes = {name: len(rows) for name, rows in parts.items()} | {"validation_folds": list(map(len, folds))}
    group_ids = {name: sorted(set(map(int, groups[rows]))) for name, rows in parts.items()} | {
        "validation_folds": [sorted(set(map(int, groups[rows]))) for rows in folds],
    }
    counts = {name: len(ids) for name, ids in group_ids.items() if name != "validation_folds"} | {
        "validation_folds": list(map(len, group_ids["validation_folds"])),
    }
    roles = parts | {f"fold_{index}": rows for index, rows in enumerate(folds)}
    class_counts = {name: dict(Counter(map(str, targets[rows]))) for name, rows in roles.items()}
    if (sizes != pin["partition_sizes"] or counts != pin["group_counts"] or class_counts != pin["class_counts"]
            or group_ids != pin.get("group_ids", group_ids)):
        raise ValueError(f"The {dataset} split counts or groups differ from the pins")
    frozen = (pins / pin["splits_file"]).read_bytes()
    if sha(frozen) != pin["splits_sha256"] or frozen != json_bytes(assignment) + b"\n":
        raise ValueError(f"The {dataset} source rows differ from the finalized split pins")
    return assignment, frozen, features, targets, groups


def prepare_suite(source_dir, pins, suite, rust_binary, reserve_root, holdout_root):
    from sklearn import __version__

    if __version__ != "1.6.1":
        raise ValueError("Diversity assignments require scikit-learn 1.6.1")
    source_dir, pins, suite, reserve, holdout = (
        Path(path).resolve() for path in (source_dir, pins, suite, reserve_root, holdout_root)
    )
    if any(a.is_relative_to(b) or b.is_relative_to(a)
           for a, b in combinations((source_dir, suite, reserve, holdout), 2)):
        raise ValueError("Source, suite, reserve and holdout roots must be separate")
    for output in (suite, reserve, holdout):
        if output.exists() and (not output.is_dir() or any(output.iterdir())):
            raise ValueError("Choose fresh output, reserve and holdout roots")
    if digest(pins / "sources.json") != DIVERSITY_POLICY["source_manifest_sha256"]:
        raise ValueError("Diversity source pins changed")
    loaded = load_pins(pins)
    staged = {dataset: checked_assignment(pins, source_dir / pin["download_filename"], dataset, pin)
              for dataset, pin in loaded.items()}
    catalogue = json_bytes(build_catalogue()) + b"\n"
    if sha(catalogue) != CATALOGUE_SHA256:
        raise ValueError("The diversity graph catalogue differs from the pins")
    policy = json_bytes({**DIVERSITY_POLICY, "rust_binary_sha256": digest(rust_binary),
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
            "dataset_sha256": pin["source_sha256"], "folds_sha256": sha(folds),
            "n_rows": len(targets), "n_classes": len(set(targets)), "n_features": features.shape[1],
            "policy_sha256": sha(policy), **DIVERSITY_SETTINGS,
        }, groups=groups, reserve=reserve / dataset, holdout=holdout / dataset)
        path.with_name("folds.json").write_bytes(folds)
        path.with_suffix(".sha256").write_text(digest(path) + "\n")
    with (suite / "policy.json").open("xb") as output:
        output.write(policy)
