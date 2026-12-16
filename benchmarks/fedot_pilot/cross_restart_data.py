import io
from collections import Counter, defaultdict
from zipfile import ZipFile

import numpy as np

from blocked_promotions_data import read_table
from cv_data import sha
from diversity_data import effective_groups
from finalist_data import PARTITIONS, validate_assignment
from frozen_data import json_bytes
from quality_gate_data import assignment_for, evenly_spaced, prepare_suite as stage_suite


def decode_records(source, pin):
    payload = source.read_bytes()
    if sha(payload) != pin["source_sha256"]:
        raise ValueError(f"Unexpected {pin['dataset']} archive fingerprint")
    columns, member = pin["source_columns"], pin["record_member"]
    with ZipFile(io.BytesIO(payload)) as archive:
        rows = read_table(archive, member, pin["member_sha256"], columns)
    if len(rows) != pin["raw_source_row_count"]:
        raise ValueError("Unexpected source row count")

    encoding = pin["encoding"]
    group_index = columns.index(encoding["group_column"])
    target_index = columns.index(encoding["target_column"])
    features = [columns.index(name) for name in encoding["copy_columns_in_order"]]
    classes = pin["class_map"]
    observations = defaultdict(list)
    for index, row in enumerate(rows):
        group = row[group_index]
        if not group:
            raise ValueError("Missing source group")
        observations[group].append((index, row))

    records = []
    for group_id, group in enumerate(sorted(observations)):
        samples = observations[group]
        labels = {row[target_index] for _, row in samples}
        if len(labels) != 1:
            raise ValueError("Source group spans classes")
        label = labels.pop()
        if label not in classes:
            continue
        selected = evenly_spaced(samples, encoding["rows_per_group_cap"])
        for index, row in selected:
            records.append((index, group_id, classes[label], tuple(float(row[i]) for i in features)))
    return sorted(records)


def split_groups(groups, labels, salt, *, development_salt=None):
    strata = defaultdict(set)
    for group, label in zip(groups, labels, strict=True):
        strata[group].add(label)
    by_label = defaultdict(list)
    for group, label in strata.items():
        if len(label) != 1:
            raise ValueError("An exact duplicate links groups from different classes")
        by_label[next(iter(label))].append(group)

    def rank(ids, seed):
        return sorted(ids, key=lambda group: (sha(f"{seed}:{group}".encode("ascii")), group))

    roles = {name: set() for name in PARTITIONS}
    folds = [set() for _ in range(5)]
    for label, group_ids in sorted(by_label.items()):
        ranked = rank(group_ids, salt)
        aside = len(ranked) // 5
        if aside < 2 or len(ranked) - 2 * aside < len(folds):
            raise ValueError("Too few independent groups for the pinned class")
        roles["test"].update(ranked[:aside])
        reserve, search = ranked[aside:2 * aside], ranked[2 * aside:]
        if development_salt is not None:
            # Only original search groups can enter the second reserve.
            eligible = rank(search, development_salt)
            search = rank(eligible[aside:] + reserve, development_salt)
            reserve = eligible[:aside]
        roles["confirmation"].update(reserve)
        for index, group in enumerate(search):
            folds[(index + label) % len(folds)].add(group)
    roles["search"] = set.union(*folds)
    return roles, folds


def derive_assignment(source, dataset, pin):
    lineage, originals, labels, vectors = zip(*decode_records(source, pin), strict=True)
    groups = effective_groups(vectors, originals)
    features = np.asarray(vectors, dtype="<f8")
    if not np.isfinite(features).all():
        raise ValueError("Nonfinite predictors in source data")
    rule = pin["split_rule"]
    parts, folds = split_groups(groups, labels, rule["salt"], development_salt=rule.get("development_salt"))
    assignment = assignment_for(dataset, groups, parts, folds)
    targets, group_array = np.asarray(labels, dtype="<i8"), np.asarray(groups, dtype="<i8")
    validate_assignment(assignment, targets, group_array, len(pin["class_map"]))
    roles = {name: assignment[name] for name in PARTITIONS}
    roles.update({f"fold_{index}": rows for index, rows in enumerate(assignment["validation_folds"])})
    predictor_groups = defaultdict(set)
    for vector, original in zip(vectors, originals, strict=True):
        predictor_groups[vector].add(original)
    counts = {
        "source_row_count": len(lineage),
        "original_group_count": len(set(originals)),
        "effective_group_count": len(set(groups)),
        "duplicate_predictor_groups": sum(count > 1 for count in Counter(vectors).values()),
        "cross_group_duplicate_predictor_groups": sum(len(ids) > 1 for ids in predictor_groups.values()),
        "row_map_sha256": sha(json_bytes(lineage) + b"\n"),
        "predictor_target_group_sha256": sha(json_bytes(list(zip(groups, labels, vectors, strict=True))) + b"\n"),
        "group_ids": {name: sorted(values) for name, values in parts.items()} |
                     {"validation_folds": [sorted(fold) for fold in folds]},
        "partition_sizes": {name: len(assignment[name]) for name in PARTITIONS} |
                           {"validation_folds": list(map(len, assignment["validation_folds"]))},
        "class_counts": {name: dict(Counter(map(str, targets[rows]))) for name, rows in roles.items()},
    }
    return assignment, features, targets, group_array, counts


def replay_assignment(pins, source, dataset, pin):
    assignment, features, targets, groups, measured = derive_assignment(source, dataset, pin)
    if measured != {field: pin[field] for field in measured}:
        raise ValueError(f"The {dataset} encoded source rows or split counts differ from the pins")
    frozen = (pins / pin["splits_file"]).read_bytes()
    if sha(frozen) != pin["splits_sha256"] or frozen != json_bytes(assignment) + b"\n":
        raise ValueError(f"The {dataset} assignments differ from the finalized split pins")
    return assignment, frozen, features, targets, groups


def prepare_suite(source_dir, pins, suite, rust_binary, reserve_root, holdout_root):
    from cv_data import CROSS_RESTART_POLICY, CROSS_RESTART_SETTINGS, REPLICATION_POLICY, REPLICATION_SOURCES_SHA256
    from frozen_data import digest

    policy = REPLICATION_POLICY if digest(pins / "sources.json") == REPLICATION_SOURCES_SHA256 else CROSS_RESTART_POLICY
    return stage_suite(source_dir, pins, suite, rust_binary, reserve_root, holdout_root,
                       policy_pin=policy, settings=CROSS_RESTART_SETTINGS, replay=replay_assignment)
