import csv
import io
import re
from collections import Counter, defaultdict
from fractions import Fraction
from functools import partial
from itertools import chain, groupby, pairwise
from zipfile import ZipFile

import numpy as np

from cv_data import BLOCKED_PROMOTIONS_POLICY, BLOCKED_PROMOTIONS_SETTINGS, checked_member, sha
from diversity_data import effective_groups
from finalist_data import PARTITIONS, validate_assignment
from frozen_data import json_bytes
from quality_gate_data import assignment_for, prepare_suite as stage_suite


def read_table(archive, member, fingerprint, columns):
    payload = checked_member(archive, member, fingerprint)
    reader = csv.reader(io.StringIO(payload.decode("ascii"), newline=""))
    header = [value.strip() for value in next(reader, [])]
    rows = list(reader)
    if header != columns or any(len(row) != len(columns) for row in rows):
        raise ValueError(f"Unexpected columns in {member}")
    return rows


def movement_records(archive, pin):
    hashes = pin["members_sha256"]

    def mapping(field, column):
        member = pin[field]
        rows = read_table(archive, member, hashes[member], ["#sequence_ID", column])
        values = {int(key): int(value) for key, value in rows}
        if len(rows) != len(values) or set(values) != set(range(1, pin["original_group_count"] + 1)):
            raise ValueError(f"Unexpected trajectory IDs in {member}")
        return values

    targets = mapping("target_member", "class_label")
    environments = mapping("environment_member", "dataset_ID")
    paths = mapping("path_member", "path_ID")
    checked_member(archive, pin["description_member"], hashes[pin["description_member"]])
    if set(paths.values()) != set(range(1, 7)):
        raise ValueError("Unexpected MovementAAL path IDs")
    encoding = pin["encoding"]
    columns = encoding["copy_columns_in_order"]
    windows = encoding["rows_per_trajectory"]
    classes = pin["class_map"]
    records, length = [], 0
    for trajectory in sorted(targets):
        member = encoding["sequence_member_pattern"].format(sequence_id=trajectory)
        rows = read_table(archive, member, hashes[member], [f"#{columns[0]}", *columns[1:]])
        length += len(rows)
        if len(rows) < windows:
            raise ValueError(f"Unexpected short trajectory in {member}")
        samples = [tuple(map(Fraction, row)) for row in rows]
        for window in range(windows):
            start = window * len(rows) // windows
            stop = (window + 1) * len(rows) // windows
            channels = list(zip(*samples[start:stop], strict=True))
            values = [sum(signal) / len(signal) for signal in channels]
            values.extend(max(signal) - min(signal) for signal in channels)
            records.append(([member, start, stop], trajectory, classes[str(targets[trajectory])], tuple(map(float, values))))
    if length != pin["source_measurement_count"]:
        raise ValueError("Unexpected MovementAAL measurement count")
    return records, {group: (environments[group], targets[group]) for group in targets}


def pen_features(strokes, units):
    xs, ys = zip(*chain.from_iterable(strokes), strict=True)
    links = [link for stroke in strokes for link in pairwise(stroke)]
    summaries = (
        max(xs) - min(xs), max(ys) - min(ys),
        sum(abs(b[0] - a[0]) for a, b in links), sum(abs(b[1] - a[1]) for a, b in links),
        xs[-1] - xs[0], ys[-1] - ys[0],
        Fraction(sum(xs), len(xs)) - min(xs), Fraction(sum(ys), len(ys)) - min(ys),
    )
    return (float(len(strokes)), float(len(xs)), *(float(value * Fraction(100, units)) for value in summaries))


def pen_records(archive, pin):
    hashes = pin["members_sha256"]
    checked_member(archive, pin["documentation_member"], hashes[pin["documentation_member"]])
    body = checked_member(archive, pin["record_member"], hashes[pin["record_member"]]).decode("utf-8")
    lines = iter(line for raw in body.splitlines() if (line := raw.strip()) and not line.startswith("//"))
    records, writers, sessions = [], {}, Counter()
    classes = pin["class_map"]
    units = pin["encoding"]["units_per_mm_by_site"]
    for row, header in enumerate(lines):
        match = re.fullmatch(r"WORD\s+(\S+)\s+(trn|tst)_(UJI|UPV)_W([0-9]{2})-(01|02)", header)
        if match is None:
            raise ValueError("Invalid UJI WORD header")
        character, phase, site, writer_text, session = match.groups()
        writer = int(writer_text)
        if writers.setdefault(writer, (phase, site)) != (phase, site):
            raise ValueError("UJI writer spans multiple sites or publisher roles")
        sessions[writer, session] += 1
        stroke_header = re.fullmatch(r"NUMSTROKES\s+([1-5])", next(lines, ""))
        if stroke_header is None:
            raise ValueError("Invalid UJI stroke count")
        strokes = []
        for _ in range(int(stroke_header[1])):
            key, count, marker, *cells = next(lines, "").split()
            if key != "POINTS" or marker != "#" or 2 * int(count) != len(cells) or not cells:
                raise ValueError("Invalid UJI stroke coordinates")
            coords = iter(map(int, cells))
            strokes.append([pair for pair, _ in groupby(zip(coords, coords, strict=True))])
        if character in classes:
            digit = classes[character]
            records.append(((writer, session, digit), row, writer, digit, pen_features(strokes, units[site])))
    if (sum(sessions.values()) != pin["raw_source_row_count"]
            or len(sessions) != 2 * pin["original_group_count"] or set(sessions.values()) != {97}
            or len({record[0] for record in records}) != len(records)):
        raise ValueError("Unexpected UJI writer sessions or digit samples")
    return [record[1:] for record in sorted(records)], writers


def group_roles(groups, metadata, rule, *, movement):
    strata = defaultdict(list)
    holdout = set()
    for group in sorted(set(groups)):
        partition, stratum = metadata[group]
        if partition == (rule["official_holdout_environment"] if movement else "tst"):
            holdout.add(group)
        else:
            strata[partition, stratum].append(group)
    reserve, folds = set(), [set() for _ in range(5)]
    for (_, stratum), group_ids in sorted(strata.items()):
        ranked = sorted(group_ids, key=lambda group: (sha(f"{rule['salt']}:{group}".encode("ascii")), group))
        count = len(ranked) // 5 if movement else rule["confirmation_groups_by_site"][stratum]
        reserve.update(ranked[:count])
        search = ranked[count:]
        if movement:
            for index, group in enumerate(search):
                folds[index % len(folds)].add(group)
        else:
            start = 0
            for fold, extent in zip(folds, rule["fold_group_count_by_site"][stratum], strict=True):
                fold.update(search[start:start + extent])
                start += extent
            if start != len(search):
                raise ValueError("UJI site quotas do not cover the search writers")
    return {"search": set.union(*folds), "confirmation": reserve, "test": holdout}, folds


def replay_assignment(pins, source, dataset, pin):
    archive_bytes = source.read_bytes()
    if sha(archive_bytes) != pin["source_sha256"]:
        raise ValueError(f"Unexpected {dataset} source fingerprint")
    movement = dataset == "uci-movement-aal"
    with ZipFile(io.BytesIO(archive_bytes)) as archive:
        records, metadata = (movement_records if movement else pen_records)(archive, pin)
    lineage, originals, labels, vectors = zip(*records, strict=True)
    groups = effective_groups(vectors, originals)
    by_vector = defaultdict(set)
    for vector, original in zip(vectors, originals, strict=True):
        by_vector[vector].add(original)
    if any(metadata[group] != metadata[original] for group, original in zip(groups, originals, strict=True)):
        raise ValueError("Linked duplicate vectors cross pinned source strata")
    features = np.asarray(vectors, dtype="<f8")
    if (features.shape != (pin["source_row_count"], pin["encoding"]["encoded_predictors"])
            or len(set(originals)) != pin["original_group_count"] or len(set(groups)) != pin["effective_group_count"]
            or sum(count > 1 for count in Counter(vectors).values()) != pin["duplicate_predictor_groups"]
            or sum(len(ids) > 1 for ids in by_vector.values()) != pin["cross_group_duplicate_predictor_groups"]
            or sha(json_bytes(lineage) + b"\n") != pin["row_map_sha256"]
            or sha(json_bytes(list(zip(groups, labels, vectors, strict=True))) + b"\n") != pin["predictor_target_group_sha256"]):
        raise ValueError(f"Unexpected {dataset} encoded source rows or fingerprint")
    parts, folds = group_roles(groups, metadata, pin["split_rule"], movement=movement)
    assignment = assignment_for(dataset, groups, parts, folds)
    targets, groups = np.asarray(labels, dtype="<i8"), np.asarray(groups, dtype="<i8")
    validate_assignment(assignment, targets, groups, len(pin["class_map"]))
    roles = {name: assignment[name] for name in PARTITIONS} | {
        f"fold_{index}": rows for index, rows in enumerate(assignment["validation_folds"])}
    counts = {name: dict(Counter(map(str, targets[rows]))) for name, rows in roles.items()}
    ids = {name: sorted(values) for name, values in parts.items()} | {"validation_folds": [sorted(fold) for fold in folds]}
    frozen = (pins / pin["splits_file"]).read_bytes()
    if (ids != pin["group_ids"] or counts != pin["class_counts"] or sha(frozen) != pin["splits_sha256"]
            or frozen != json_bytes(assignment) + b"\n"):
        raise ValueError(f"The {dataset} assignments differ from the finalized split pins")
    return assignment, frozen, features, targets, groups


prepare_suite = partial(stage_suite, policy_pin=BLOCKED_PROMOTIONS_POLICY,
                        settings=BLOCKED_PROMOTIONS_SETTINGS, replay=replay_assignment)
