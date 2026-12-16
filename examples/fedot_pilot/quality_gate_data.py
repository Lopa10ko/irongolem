import csv
import hashlib
import io
import re
from collections import Counter, defaultdict
from decimal import Decimal
from itertools import combinations
from math import isfinite
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from cv_data import (
    BLOCKED_PROMOTIONS_MODE, CATALOGUE_SHA256, CV_PROFILE, QUALITY_GATE_POLICY, QUALITY_GATE_SETTINGS,
    checked_member, finalist_harness_sha256, load_pins, sha,
)
from diversity_data import effective_groups
from finalist_data import PARTITIONS, validate_assignment
from frozen_data import digest, json_bytes, write_sealed_split
from graph_catalogue import build_catalogue


def evenly_spaced(records, cap):
    count = min(cap, len(records))
    return [records[i * (len(records) - 1) // max(1, count - 1)] for i in range(count)]


def read_parkinsons(archive, pin):
    members = {name: checked_member(archive, name, expected) for name, expected in pin["members_sha256"].items()}
    reader = csv.DictReader(io.StringIO(members[pin["record_member"]].decode("ascii"), newline=""))
    encoding = pin["encoding"]
    columns = encoding["copy_columns_in_order"]
    group_column, target_column = encoding["group_column"], encoding["target_column"]
    label_bounds = encoding["label_lower_bounds_for_next_band"]
    fields = reader.fieldnames or []
    if (len(fields) != pin["source_column_count"] or len(set(fields)) != len(fields)
            or not set([*columns, group_column, target_column, "test_time"]).issubset(fields)):
        raise ValueError("Unexpected Parkinsons CSV columns")
    subjects = defaultdict(list)
    raw_vectors = Counter()
    for row_id, cells in enumerate(reader):
        if None in cells or None in cells.values():
            raise ValueError("Unexpected Parkinsons CSV row width")
        subject = int(cells[group_column])
        time, motor = Decimal(cells["test_time"]), Decimal(cells[target_column])
        vector = tuple(float(cells[name]) for name in columns)
        if not (time.is_finite() and motor.is_finite() and all(map(isfinite, vector))):
            raise ValueError("Nonfinite Parkinsons source value")
        label = encoding["minimum_label"] + sum(motor >= bound for bound in label_bounds)
        subjects[subject].append((time, (row_id, subject, label, vector)))
        raw_vectors[vector] += 1
    if (sum(raw_vectors.values()) != pin["raw_source_row_count"]
            or set(subjects) != set(range(1, pin["original_group_count"] + 1))
            or sum(count > 1 for count in raw_vectors.values()) != pin["raw_duplicate_predictor_groups"]):
        raise ValueError("Unexpected Parkinsons source rows, subjects or repeated predictors")
    return sorted(record for rows in subjects.values()
                  for _, record in evenly_spaced(sorted(rows), encoding["max_rows_per_subject"]))


def parse_watch_member(payload, participant, encoding, codes):
    header, separator, body = payload.decode("ascii").partition("\n@data\n")
    attrs = dict(re.findall(r'^@attribute "([^"]+)" (.+)$', header, re.MULTILINE))
    names = list(attrs)
    if (not separator or len(names) != header.count("@attribute ")
            or not names or names[0] != encoding["class_column"] or names[-1] != encoding["metadata_group_column"]
            or any(attrs.get(name, "").strip().lower() != "numeric" for name in encoding["copy_columns_in_order"])):
        raise ValueError("Unexpected WISDM ARFF columns")
    indices = [names.index(name) for name in encoding["copy_columns_in_order"]]
    rows = []
    for values in csv.reader(line for line in body.splitlines() if line.strip()):
        if len(values) != len(names) or values[0].strip() not in codes or int(values[-1]) != participant:
            raise ValueError("Unexpected WISDM ARFF row width, activity or participant")
        vector = tuple(float(values[i]) for i in indices)
        if not all(map(isfinite, vector)):
            raise ValueError("Nonfinite WISDM predictor")
        rows.append((values[0].strip(), vector))
    return rows


def read_wisdm(archive, pin):
    expected = pin["members_sha256"]
    key_member = pin["activity_key_member"]
    key = checked_member(archive, key_member, expected[key_member]).decode("ascii")
    codes = {code: name for name, code in (line.split(" = ") for line in key.splitlines() if line.strip())}
    classes, encoding = pin["class_map"], pin["encoding"]
    if {code: codes[code] for code in classes} != pin["class_names"]:
        raise ValueError("Unexpected WISDM activity key")
    pattern = r"wisdm-dataset/arff_files/watch/accel/data_(\d+)_accel_watch\.arff"
    matches = [match for name in archive.namelist() if (match := re.fullmatch(pattern, name))]
    members = sorted((int(match[1]), match[0]) for match in matches)
    participants = sorted(set(range(1600, 1651)).difference(pin["participant_ids_missing_arff"]))
    if ([participant for participant, _ in members] != participants
            or {path for _, path in members} != set(expected) - {key_member}):
        raise ValueError("Unexpected WISDM ARFF member list or missing participants")
    records, missing = [], []
    raw_rows = 0
    for participant, path in members:
        body = checked_member(archive, path, expected[path])
        rows = parse_watch_member(body, participant, encoding, codes)
        raw_rows += len(rows)
        offsets = defaultdict(list)
        for index, (code, _) in enumerate(rows):
            offsets[code].append(index)
        selected = []
        cap = encoding["max_windows_per_activity_per_participant"]
        for code, label in classes.items():
            if not offsets[code]:
                missing.append([participant, code])
            selected.extend((idx, label) for idx in evenly_spaced(offsets[code], cap))
        records.extend(((path, idx), participant, label, rows[idx][1]) for idx, label in sorted(selected))
    if raw_rows != pin["source_watch_accelerometer_rows"] or missing != pin["participant_activities_missing_arff_rows"]:
        raise ValueError("Unexpected WISDM source rows or absent participant activities")
    return records


def group_roles(ordered, test_count, reserve_count, fold_count):
    search = ordered[test_count + reserve_count:]
    parts = {"test": ordered[:test_count], "confirmation": ordered[test_count:test_count + reserve_count],
             "search": search}
    return parts, [search[index::fold_count] for index in range(fold_count)]


def parkinsons_roles(groups, labels, pin):
    rule = pin["split_rule"]
    counts = defaultdict(Counter)
    for group, label in zip(groups, labels, strict=True):
        counts[group][label] += 1
    totals = Counter(labels)
    candidates = []
    for seed in range(rule["candidate_seed_start"], rule["candidate_seed_end_inclusive"] + 1):
        ordered = sorted(counts, key=lambda group: (sha(f"{rule['salt']}:{seed}:{group}".encode("ascii")), group))
        parts, folds = group_roles(ordered, rule["test_groups"], rule["confirmation_groups"], rule["search_fold_count"])
        eligible, imbalance = True, 0
        for role, selected in list(parts.items()) + [("validation", fold) for fold in folds]:
            stage = "validation" if role == "validation" else "partition"
            for label, total in totals.items():
                label_counts = [counts[group][label] for group in selected]
                rows = sum(label_counts)
                if (rows < rule[f"minimum_{stage}_rows_per_class"]
                        or sum(count > 0 for count in label_counts) < rule[f"minimum_{stage}_groups_per_class"]):
                    eligible = False
                if role != "search":
                    imbalance += (len(counts) * rows - len(selected) * total) ** 2
        if eligible:
            candidates.append((imbalance, seed, parts, folds))
    if len(candidates) != rule["eligible_candidate_count"] or not candidates:
        raise ValueError("Unexpected number of eligible Parkinsons group assignments")
    imbalance, seed, parts, folds = min(candidates, key=lambda candidate: candidate[:2])
    if (imbalance, seed) != (rule["winning_imbalance"], rule["winning_seed"]):
        raise ValueError("Parkinsons group assignment differs from the pinned winner")
    return parts, folds


def assignment_for(dataset, groups, group_parts, group_folds):
    def rows_for(selected):
        selected = set(selected)
        return [index for index, group in enumerate(groups) if group in selected]

    return {"version": 1, "dataset": dataset, **{name: rows_for(group_parts[name]) for name in PARTITIONS},
            "validation_folds": [rows_for(selected) for selected in group_folds]}


def checked_assignment(pins, source, dataset, pin):
    is_watch = dataset == "uci-wisdm-watch"
    with source.open("rb") as payload:
        fingerprint = hashlib.sha256()
        for chunk in iter(lambda: payload.read(1024 * 1024), b""):
            fingerprint.update(chunk)
        if fingerprint.hexdigest() != pin["source_sha256"]:
            raise ValueError(f"Unexpected {dataset} source fingerprint")
        with ZipFile(payload) as archive:
            records = (read_wisdm if is_watch else read_parkinsons)(archive, pin)
    lineage, originals, labels, vectors = zip(*records, strict=True)
    groups = effective_groups(vectors, originals)
    predictor_groups = defaultdict(set)
    for vector, original in zip(vectors, originals, strict=True):
        predictor_groups[vector].add(original)
    features = np.asarray(vectors, dtype="<f8")
    encoded_rows = list(zip(groups, labels, vectors, strict=True))
    if (features.shape != (pin["source_row_count"], pin["encoding"]["encoded_predictors"])
            or len(set(originals)) != pin["original_group_count"] or len(set(groups)) != pin["effective_group_count"]
            or sum(count > 1 for count in Counter(vectors).values()) != pin["duplicate_predictor_groups"]
            or sum(len(ids) > 1 for ids in predictor_groups.values()) != pin.get("cross_group_duplicate_predictor_groups", 0)
            or sha(json_bytes(lineage) + b"\n") != pin["row_map_sha256"]
            or sha(json_bytes(encoded_rows) + b"\n") != pin["predictor_target_group_sha256"]):
        raise ValueError(f"Unexpected {dataset} encoded source rows or fingerprint")
    if is_watch:
        counts, salt = pin["group_counts"], pin["split_rule"]["salt"]
        ordered = sorted(set(groups), key=lambda group: (sha(f"{salt}:{group}".encode("ascii")), group))
        parts, folds = group_roles(ordered, counts["test"], counts["confirmation"], len(counts["validation_folds"]))
    else:
        parts, folds = parkinsons_roles(groups, labels, pin)
    assignment = assignment_for(dataset, groups, parts, folds)
    targets, groups = np.asarray(labels, dtype="<i8"), np.asarray(groups, dtype="<i8")
    validate_assignment(assignment, targets, groups, len(pin["class_map"]))
    roles = {name: assignment[name] for name in PARTITIONS}
    fold_rows = assignment["validation_folds"]
    sizes = {name: len(rows) for name, rows in roles.items()} | {"validation_folds": list(map(len, fold_rows))}
    group_ids = {name: sorted(ids) for name, ids in parts.items()} | {"validation_folds": [sorted(ids) for ids in folds]}
    counts = {name: len(ids) for name, ids in parts.items()} | {"validation_folds": list(map(len, folds))}
    roles.update({f"fold_{index}": rows for index, rows in enumerate(fold_rows)})
    class_counts = {name: dict(Counter(map(str, targets[rows]))) for name, rows in roles.items()}
    if (sizes != pin["partition_sizes"] or group_ids != pin["group_ids"] or counts != pin["group_counts"]
            or class_counts != pin["class_counts"]):
        raise ValueError(f"The {dataset} split counts or groups differ from the pins")
    if "class_group_counts" in pin:
        class_group_counts = {name: {label: len(set(groups[rows][targets[rows] == int(label)]))
                                     for label in class_counts[name]} for name, rows in roles.items()}
        if class_group_counts != pin["class_group_counts"]:
            raise ValueError(f"The {dataset} per-class group counts differ from the pins")
    frozen = (pins / pin["splits_file"]).read_bytes()
    if sha(frozen) != pin["splits_sha256"] or frozen != json_bytes(assignment) + b"\n":
        raise ValueError(f"The {dataset} source rows differ from the finalized split pins")
    return assignment, frozen, features, targets, groups


def prepare_suite(source_dir, pins, suite, rust_binary, reserve_root, holdout_root, *,
                  policy_pin=QUALITY_GATE_POLICY, settings=QUALITY_GATE_SETTINGS, replay=checked_assignment):
    from sklearn import __version__

    if __version__ != "1.6.1":
        raise ValueError("CV quality gate assignments require scikit-learn 1.6.1")
    blocked_promotions = policy_pin["mode"] == BLOCKED_PROMOTIONS_MODE
    if blocked_promotions and any(Path(root).absolute() != Path(root).resolve()
                                  for root in (source_dir, suite, reserve_root, holdout_root)):
        raise ValueError("Blocked promotions requires paths without redirected roots")
    source_dir, pins, suite, reserve, holdout = (
        Path(path).resolve() for path in (source_dir, pins, suite, reserve_root, holdout_root)
    )
    if any(a.is_relative_to(b) or b.is_relative_to(a)
           for a, b in combinations((source_dir, suite, reserve, holdout), 2)):
        raise ValueError("Source, suite, reserve and holdout roots must be separate")
    for output in (suite, reserve, holdout):
        if output.exists() and (not output.is_dir() or any(output.iterdir())):
            raise ValueError("Choose fresh output, reserve and holdout roots")
    if digest(pins / "sources.json") != policy_pin["source_manifest_sha256"]:
        raise ValueError("Finalist source pins changed")
    loaded = load_pins(pins)
    staged = {dataset: replay(pins, source_dir / pin["download_filename"], dataset, pin)
              for dataset, pin in loaded.items()}
    catalogue = json_bytes(build_catalogue()) + b"\n"
    if sha(catalogue) != CATALOGUE_SHA256:
        raise ValueError("The CV quality gate graph catalogue differs from the pins")
    policy = json_bytes({**policy_pin, "rust_binary_sha256": digest(rust_binary),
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
            "n_rows": len(targets), "n_classes": len(pin["class_map"]), "n_features": features.shape[1],
            "policy_sha256": sha(policy), **settings,
            **({"reserve_root": str(reserve)} if blocked_promotions else {}),
        }, groups=groups, reserve=reserve / dataset, holdout=holdout / dataset)
        path.with_name("folds.json").write_bytes(folds)
        path.with_suffix(".sha256").write_text(digest(path) + "\n")
    with (suite / "policy.json").open("xb") as output:
        output.write(policy)
