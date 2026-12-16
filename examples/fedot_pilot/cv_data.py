import csv
import hashlib
import io
import json
import re
import subprocess
from pathlib import Path
from zipfile import ZipFile

from frozen_data import digest, json_bytes, retained_source_rows, write_sealed_split

PIN_DIR = Path(__file__).resolve().parents[2] / "specs/004-cv-winner-selection/data"
SOURCES_SHA256 = "755cb86615a550052c9586d465c7e94f5bfa4e4aeb22da7fb7dde453e18b62b1"
DISTINCT_PIN_DIR = PIN_DIR.parents[1] / "005-rust-search-policy/data"
DISTINCT_SOURCES_SHA256 = "aa6628d68bb274f34d01e17b2d3a9c17896ae36019cd7944ba4e4f567c3e6867"
TIMED_PIN_DIR = PIN_DIR.parents[1] / "006-fixed-time-benchmark/data"
TIMED_SOURCES_SHA256 = "0aea81bb3f7f2815f4d20fcc10e5a54fcb5a3146a818107ed3e162a0565ca05b"
FINALIST_PIN_DIR = PIN_DIR.parents[1] / "007-finalist-confirmation/data"
FINALIST_SOURCES_SHA256 = "a660f3947cf07e137b205d78432f33ac03d36378dc157b42c06f88740da78694"
DIVERSITY_PIN_DIR = PIN_DIR.parents[1] / "008-diversity-aware-shortlisting/data"
DIVERSITY_SOURCES_SHA256 = "5103e75ae7e3efe380f4f901f76cf657445b8d485e7ea160f332fd8d4e4ae8d0"
QUALITY_GATE_PIN_DIR = PIN_DIR.parents[1] / "009-cv-quality-gate/data"
QUALITY_GATE_SOURCES_SHA256 = "b8e77864e0f69a3f9bec0c7d35d8740ea8cb78790421549f92408ecb7c7d0b17"
BLOCKED_PROMOTIONS_PIN_DIR = PIN_DIR.parents[1] / "010-blocked-promotions/data"
BLOCKED_PROMOTIONS_SOURCES_SHA256 = "d09f3d9455b3d4dae290432ab709f50b3878cec0638e698abfa5ae276cb85cd1"
CROSS_RESTART_PIN_DIR = PIN_DIR.parents[1] / "011-cross-restart-cache/data"
CROSS_RESTART_SOURCES_SHA256 = "c25a882ed12c6515bfaf7ee54dd57114767df5f4d971ce6af04ca2739e55c549"
REPLICATION_PIN_DIR = PIN_DIR.parents[1] / "012-core-evaluation-cache/data"
REPLICATION_SOURCES_SHA256 = "7e1ee607196c4e6c4d2d4cd26ed51f07a1f69e7ac88a3fd7ab568398b0f2f117"
CATALOGUE_SHA256 = "bd0afb95942f9339d20b9603f7fb3e3520710ae6890ffc6b602f54f15baf5092"
DATASETS = ("har", "students")
DISTINCT_DATASETS = ("vertebral", "waveform")
TIMED_DATASETS = ("ann-thyroid", "wine-quality-white")
FINALIST_DATASETS = ("uci-cmc", "uci-deterding-vowel")
DIVERSITY_DATASETS = ("uci-emg-gestures", "uci-mice-protein-expression")
QUALITY_GATE_DATASETS = ("uci-parkinsons-telemonitoring", "uci-wisdm-watch")
BLOCKED_PROMOTIONS_DATASETS = ("uci-movement-aal", "uci-uji-pen-characters-v2")
CROSS_RESTART_DATASETS = ("uci-parkinsons-replicated", "uci-anuran-calls")
DISTINCT_POLICY = "distinct-v1"
GOLEM_POLICY = "native-golem-0.5.0"
CV_PROFILE = "branching_cv"
FOLD_COUNT = 5
FIT_BUDGET = 300
HAR_SIGNALS = ("total_acc_x", "total_acc_y", "total_acc_z", "body_gyro_x", "body_gyro_y", "body_gyro_z")
POLICY = {
    "version": 1,
    "rust_policy": DISTINCT_POLICY,
    "golem_policy": GOLEM_POLICY,
    "catalogue_sha256": CATALOGUE_SHA256,
    "source_manifest_sha256": DISTINCT_SOURCES_SHA256,
    "datasets": list(DISTINCT_DATASETS),
    "seeds": list(range(1, 11)),
    "settings": {"fit_budget": FIT_BUDGET, "fit_seed": 42, "folds": FOLD_COUNT,
                 "population": 6, "max_steps": 9, "workers": 1, "threads": 1,
                 "order": "rust first on odd seeds, golem first on even seeds"},
}
TIMED_SETTINGS = {"mode": "fixed_time", "time_budget_ns": 60_000_000_000, "shutdown_tolerance_ns": 2_000_000_000}
TIMED_POLICY = {
    **POLICY, **TIMED_SETTINGS,
    "source_manifest_sha256": TIMED_SOURCES_SHA256,
    "datasets": list(TIMED_DATASETS),
    "settings": {key: value for key, value in POLICY["settings"].items() if key not in ("fit_budget", "max_steps")},
}
FINALIST_MODE = "finalist_confirmation"
FINALIST_SETTINGS = {**TIMED_SETTINGS, "suite_profile": FINALIST_MODE}
FINALIST_POLICY = {
    **TIMED_POLICY, "mode": FINALIST_MODE,
    "source_manifest_sha256": FINALIST_SOURCES_SHA256,
    "datasets": list(FINALIST_DATASETS), "seeds": list(range(1, 51)),
    "control_time_budget_ns": 90_000_000_000, "confirmation_budget_ns": 30_000_000_000,
    "settings": {**TIMED_POLICY["settings"], "trials": 10, "restarts": 5,
                 "order": "rotate confirmation, rust, golem by trial and dataset"},
}
DIVERSITY_MODE = "diversity_shortlisting"
DIVERSITY_SETTINGS = {**TIMED_SETTINGS, "suite_profile": DIVERSITY_MODE}
DIVERSITY_POLICY = {
    **FINALIST_POLICY, "mode": DIVERSITY_MODE, "datasets": list(DIVERSITY_DATASETS),
    "source_manifest_sha256": DIVERSITY_SOURCES_SHA256,
    "settings": {**FINALIST_POLICY["settings"], "order": "rotate shared, rust, golem by trial and dataset",
                 "confirmation_order": "alternate existing, diversity by trial and dataset",
                 "candidate_pool": 10},
}
QUALITY_GATE_MODE = "cv_quality_gate"
QUALITY_GATE_SETTINGS = {**TIMED_SETTINGS, "suite_profile": QUALITY_GATE_MODE}
QUALITY_GATE_POLICY = {
    **TIMED_POLICY, "mode": QUALITY_GATE_MODE, "datasets": list(QUALITY_GATE_DATASETS),
    "source_manifest_sha256": QUALITY_GATE_SOURCES_SHA256,
    "seeds": FINALIST_POLICY["seeds"], "confirmation_budget_ns": FINALIST_POLICY["confirmation_budget_ns"],
    "cv_margin": "0.010",
    "settings": {**TIMED_POLICY["settings"], "trials": 10, "restarts": 5,
                 "order": "shared searches in pinned dataset order per trial",
                 "confirmation_order": "shared confirmation in pinned dataset order per trial",
                 "candidate_pool": DIVERSITY_POLICY["settings"]["candidate_pool"]},
}
BLOCKED_PROMOTIONS_MODE = "blocked_promotions"
BLOCKED_PROMOTIONS_SETTINGS = {**TIMED_SETTINGS, "suite_profile": BLOCKED_PROMOTIONS_MODE}
BLOCKED_PROMOTIONS_POLICY = {
    **QUALITY_GATE_POLICY, "mode": BLOCKED_PROMOTIONS_MODE, "datasets": list(BLOCKED_PROMOTIONS_DATASETS),
    "source_manifest_sha256": BLOCKED_PROMOTIONS_SOURCES_SHA256,
}
GATED_MODES = (QUALITY_GATE_MODE, BLOCKED_PROMOTIONS_MODE)
GATED_COHORTS = (QUALITY_GATE_DATASETS, BLOCKED_PROMOTIONS_DATASETS)
CROSS_RESTART_MODE = "cross_restart_cache"
CROSS_RESTART_ARMS = ("rust", "cached")
CROSS_RESTART_SETTINGS = {**TIMED_SETTINGS, "suite_profile": CROSS_RESTART_MODE}
CROSS_RESTART_POLICY = {
    **TIMED_POLICY, "mode": CROSS_RESTART_MODE, "datasets": list(CROSS_RESTART_DATASETS),
    "source_manifest_sha256": CROSS_RESTART_SOURCES_SHA256, "seeds": list(range(1, 6)),
    "confirmation_budget_ns": FINALIST_POLICY["confirmation_budget_ns"],
    "settings": {**QUALITY_GATE_POLICY["settings"], "trials": 1,
                 "order": "alternate rust and cached by dataset",
                 "confirmation_order": "alternate rust and cached by dataset"},
}
REPLICATION_POLICY = {**CROSS_RESTART_POLICY, "source_manifest_sha256": REPLICATION_SOURCES_SHA256}
PERMANENT_SEAL_MODES = (BLOCKED_PROMOTIONS_MODE, CROSS_RESTART_MODE)


def finalist_mode(dataset):
    if dataset in CROSS_RESTART_DATASETS:
        return CROSS_RESTART_MODE
    if dataset in BLOCKED_PROMOTIONS_DATASETS:
        return BLOCKED_PROMOTIONS_MODE
    if dataset in QUALITY_GATE_DATASETS:
        return QUALITY_GATE_MODE
    if dataset in DIVERSITY_DATASETS:
        return DIVERSITY_MODE
    if dataset in FINALIST_DATASETS:
        return FINALIST_MODE
    return None


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def row_hash(rows):
    return sha(json_bytes(rows))


def checked_member(archive, name, expected):
    payload = archive.read(name)
    if sha(payload) != expected:
        raise ValueError(f"Unexpected source fingerprint for {name}")
    return payload


def load_pins(directory=PIN_DIR):
    directory = Path(directory)
    contents = (directory / "sources.json").read_bytes()
    source_sha = sha(contents)
    indexed = (DIVERSITY_SOURCES_SHA256, QUALITY_GATE_SOURCES_SHA256, BLOCKED_PROMOTIONS_SOURCES_SHA256,
               CROSS_RESTART_SOURCES_SHA256, REPLICATION_SOURCES_SHA256)
    if source_sha not in (SOURCES_SHA256, DISTINCT_SOURCES_SHA256, TIMED_SOURCES_SHA256,
                          FINALIST_SOURCES_SHA256, *indexed):
        raise ValueError("CV source pins changed")
    index = json.loads(contents)
    if source_sha not in indexed:
        return index
    pins = {}
    for dataset, entry in index.items():
        payload = (directory / entry["manifest"]).read_bytes()
        if sha(payload) != entry["manifest_sha256"]:
            raise ValueError(f"CV source pin changed for {dataset}")
        pin = json.loads(payload)
        if pin["dataset"] != dataset:
            raise ValueError(f"CV source pin names the wrong dataset for {dataset}")
        pins[dataset] = {**pin, "download_filename": entry["download_filename"]}
    return pins


def validate_membership(folds, development, test):
    if (len(folds) != FOLD_COUNT or any(not part or part != sorted(set(part)) for part in folds)
            or sorted(row for part in folds for row in part) != development
            or set(development).intersection(test)):
        raise ValueError("CV validation folds must partition development without test rows")
    dev = set(development)
    return [(sorted(dev.difference(part)), part) for part in folds]


def read_policy(suite):
    payload = (Path(suite) / "policy.json").read_bytes()
    policy = json.loads(payload)
    binary = policy.get("rust_binary_sha256")
    mode = policy.get("mode")
    expected = TIMED_POLICY if mode == "fixed_time" else POLICY
    if mode == FINALIST_MODE:
        expected = {**FINALIST_POLICY, "harness_sha256": finalist_harness_sha256()}
    elif mode == DIVERSITY_MODE:
        expected = {**DIVERSITY_POLICY, "harness_sha256": finalist_harness_sha256()}
    elif mode == QUALITY_GATE_MODE:
        expected = {**QUALITY_GATE_POLICY, "harness_sha256": finalist_harness_sha256()}
    elif mode == BLOCKED_PROMOTIONS_MODE:
        expected = {**BLOCKED_PROMOTIONS_POLICY, "harness_sha256": finalist_harness_sha256()}
    elif mode == CROSS_RESTART_MODE:
        pinned = (REPLICATION_POLICY if policy.get("source_manifest_sha256") == REPLICATION_SOURCES_SHA256
                  else CROSS_RESTART_POLICY)
        expected = {**pinned, "harness_sha256": finalist_harness_sha256()}
    if not isinstance(binary, str) or not re.fullmatch(r"[a-f0-9]{64}", binary) or policy != {
        **expected, "rust_binary_sha256": binary,
    }:
        raise ValueError("The benchmark policy differs from the pins")
    return policy, sha(payload)


def finalist_harness_sha256():
    directory = Path(__file__).resolve().parent
    files = sorted(path for path in directory.iterdir()
                   if path.suffix in (".py", ".rs") and not path.name.startswith("test_"))
    return sha(json_bytes({path.name: digest(path) for path in files} |
                          {"Cargo.lock": digest(directory.parents[1] / "Cargo.lock")}))


def cv_folds(frozen, path, pins_dir=None):
    manifest = frozen.manifest
    dataset = manifest["dataset_id"]
    timed = dataset in TIMED_DATASETS
    distinct = dataset in DISTINCT_DATASETS
    mode = finalist_mode(dataset)
    if mode == CROSS_RESTART_MODE:
        expected_dir, settings = CROSS_RESTART_PIN_DIR, CROSS_RESTART_SETTINGS
    elif mode == BLOCKED_PROMOTIONS_MODE:
        expected_dir, settings = BLOCKED_PROMOTIONS_PIN_DIR, BLOCKED_PROMOTIONS_SETTINGS
    elif mode == QUALITY_GATE_MODE:
        expected_dir, settings = QUALITY_GATE_PIN_DIR, QUALITY_GATE_SETTINGS
    elif mode == DIVERSITY_MODE:
        expected_dir, settings = DIVERSITY_PIN_DIR, DIVERSITY_SETTINGS
    elif mode == FINALIST_MODE:
        expected_dir, settings = FINALIST_PIN_DIR, FINALIST_SETTINGS
    elif timed:
        expected_dir, settings = TIMED_PIN_DIR, TIMED_SETTINGS
    else:
        expected_dir, settings = (DISTINCT_PIN_DIR if distinct else PIN_DIR), {}
    policy_digest = None
    if timed or distinct or mode:
        policy, policy_digest = read_policy(frozen.path.resolve().parents[2])
        if mode == CROSS_RESTART_MODE:
            if policy["source_manifest_sha256"] == REPLICATION_SOURCES_SHA256:
                expected_dir = REPLICATION_PIN_DIR
            if pins_dir is not None and digest(Path(pins_dir) / "sources.json") != policy["source_manifest_sha256"]:
                raise ValueError("Cache assignment differs from the active policy")
        if dataset not in policy["datasets"] or any(manifest.get(key) != value for key, value in settings.items()):
            raise ValueError("CV policy does not match the development dataset")
    pin = load_pins(expected_dir if pins_dir is None else pins_dir)[dataset]
    if policy_digest != manifest.get("policy_sha256"):
        raise ValueError("CV policy fingerprint differs from the development manifest")
    contents = Path(path).read_bytes()
    expected_hash = pin["splits_sha256" if mode else "folds_sha256"]
    expected_source = pin["source_sha256" if mode in (DIVERSITY_MODE, CROSS_RESTART_MODE, *GATED_MODES) else "archive_sha256"]
    if (sha(contents) != expected_hash or manifest["folds_sha256"] != expected_hash
            or manifest["dataset_sha256"] != expected_source or manifest["profile"] != CV_PROFILE):
        raise ValueError("CV source or fold fingerprints differ from the pins")
    assignment = json.loads(contents)
    splits = manifest["splits"]
    outside_search = splits["test"]
    if mode:
        if (assignment["search"] != splits["development"]
                or assignment["confirmation"] != splits["confirmation"]):
            raise ValueError("CV split does not match the pinned rows")
        outside_search = splits["confirmation"] + outside_search
    if (assignment["dataset"] != dataset or assignment["test"] != splits["test"]
            or sorted(splits["development"] + outside_search) != list(range(manifest["n_rows"]))):
        raise ValueError("CV split does not match the pinned rows")
    if timed and assignment["source_rows"] != manifest.get("source_row_ids"):
        raise ValueError("CV split does not match the retained source row IDs")
    return validate_membership(assignment["validation_folds"], splits["development"], outside_search)


def har_data(path, pin):
    import numpy as np
    from sklearn.model_selection import StratifiedGroupKFold

    with ZipFile(path) as outer:
        inner = checked_member(outer, "UCI HAR Dataset.zip", pin["inner_sha256"])
    with ZipFile(io.BytesIO(inner)) as source:
        def load(part, name, dtype=np.float64):
            member = f"UCI HAR Dataset/{part}/{name}"
            return np.loadtxt(io.BytesIO(checked_member(source, member, pin["members_sha256"][member])), dtype=dtype)

        datasets = []
        for part in ("train", "test"):
            subjects = load(part, f"subject_{part}.txt", int)
            targets = load(part, f"y_{part}.txt", int) - 1
            moments = []
            for name in HAR_SIGNALS:
                windows = load(part, f"Inertial Signals/{name}_{part}.txt")
                if windows.shape != (len(subjects), 128):
                    raise ValueError("Invalid HAR window dimensions")
                moments.extend((windows.mean(axis=1), windows.std(axis=1, ddof=0)))
            datasets.append((np.column_stack(moments), targets, subjects))
    (train_x, train_y, train_groups), (test_x, test_y, test_groups) = datasets
    if ((len(train_y), len(test_y)) != (7352, 2947)
            or set(train_groups).intersection(test_groups)):
        raise ValueError("Invalid official HAR partition")
    splitter = StratifiedGroupKFold(n_splits=FOLD_COUNT, shuffle=True, random_state=43)
    folds = [sorted(score.tolist()) for _, score in splitter.split(train_x, train_y, train_groups)]
    return (np.vstack([train_x, test_x]), np.r_[train_y, test_y], np.r_[train_groups, test_groups],
            list(range(len(train_y), len(train_y) + len(test_y))), folds)


def student_data(path, pin):
    import numpy as np
    from sklearn.model_selection import StratifiedKFold, train_test_split

    with ZipFile(path) as source:
        payload = checked_member(source, "data.csv", pin["csv_sha256"])
    reader = csv.reader(io.StringIO(payload.decode("utf-8-sig")), delimiter=";")
    header = [column.strip() for column in next(reader)]
    columns = [header.index(name) for name in pin["columns"]]
    class_column = header.index("Target")
    records = list(reader)
    features = np.array([[float(row[i]) for i in columns] for row in records], dtype=np.float64)
    targets = np.array([pin["class_map"][row[class_column]] for row in records])
    dev, test = train_test_split(np.arange(len(targets)), test_size=0.20, random_state=42, stratify=targets)
    dev.sort()
    splitter = StratifiedKFold(n_splits=FOLD_COUNT, shuffle=True, random_state=43)
    folds = [sorted(dev[score].tolist()) for _, score in splitter.split(features[dev], targets[dev])]
    return features, targets, None, sorted(test.tolist()), folds


def numeric_data(path, pin, dataset):
    import numpy as np

    with ZipFile(path) as source:
        payload = checked_member(source, pin["member"], pin["member_sha256"])
    if dataset == "waveform":
        payload = subprocess.run(["gzip", "-dc"], input=payload, capture_output=True, check=True).stdout
    if sha(payload) != pin["decoded_sha256"]:
        raise ValueError(f"{dataset} decoded contents differ from the pin")
    lines = [line for line in payload.decode("ascii").splitlines() if line.strip()]
    records = list(csv.reader(lines)) if dataset == "waveform" else [line.split() for line in lines]
    width = len(pin["columns"])
    source_width = 22 if dataset == "waveform" else 7
    if len(records) != pin["source_rows"] or any(len(row) != source_width for row in records):
        raise ValueError(f"{dataset} source dimensions differ from the pin")
    features = np.array([row[:width] for row in records], dtype=np.float64)
    targets = np.array([pin["class_map"][row[-1]] for row in records])
    test, folds = [], [[] for _ in range(FOLD_COUNT)]
    for label in sorted(pin["class_map"].values()):
        members = np.flatnonzero(targets == label).tolist()
        ordered = sorted(members, key=lambda row: (sha(f"{dataset}:holdout:42:{row}".encode("ascii")), row))
        count = (len(ordered) + 2) // 5
        test.extend(ordered[:count])
        development = sorted(ordered[count:], key=lambda row: (sha(f"{dataset}:fold:43:{row}".encode("ascii")), row))
        for index, row in enumerate(development):
            folds[(index + label) % FOLD_COUNT].append(row)
    return features, targets, None, sorted(test), [sorted(fold) for fold in folds]


def timed_data(path, pin, dataset):
    import numpy as np

    with ZipFile(path) as source:
        members = {name: checked_member(source, name, checksum)
                   for name, checksum in pin["members_sha256"].items()}
    tables = [[line for line in members[name].decode("ascii").splitlines() if line.strip()]
              for name in pin["record_members"]]
    boundary = pin["source_boundary"]
    if boundary is None:
        header, *records = csv.reader(tables[0], delimiter=";")
        if header != [*pin["columns"], "quality"] or any(len(row) != len(header) for row in records):
            raise ValueError("Unexpected Wine Quality source columns")
        columns = range(len(pin["columns"]))
    else:
        records = [line.split() for table in tables for line in table]
        if len(tables[0]) != boundary or any(len(row) != 22 or set(row[1:16]) - {"0", "1"} for row in records):
            raise ValueError("Unexpected ANN Thyroid source dimensions or partition")
        columns = pin["columns"]
    if len(records) != pin["source_row_count"]:
        raise ValueError(f"Unexpected {dataset} source row count")
    features = np.array([[row[column] for column in columns] for row in records], dtype=np.float64)
    labels = np.array([row[-1] for row in records])
    retained = retained_source_rows(features, labels, boundary)
    if (len(retained) != pin["retained_row_count"]
            or len(features) - len(retained) != pin["duplicate_rows_removed"]):
        raise ValueError(f"Unexpected {dataset} retained row count")
    source_rows = retained.tolist()
    targets = np.array([pin["class_map"][label] for label in labels[retained]])

    def rank(rows, phase, seed):
        return sorted(rows, key=lambda row: (
            sha(f"{dataset}:{phase}:{seed}:{source_rows[row]}".encode("ascii")), source_rows[row],
        ))

    test, folds = [], [[] for _ in range(FOLD_COUNT)]
    for label in sorted(set(pin["class_map"].values())):
        rows = np.flatnonzero(targets == label).tolist()
        if boundary is None:
            ordered = rank(rows, "holdout", 42)
            count = (len(rows) + 2) // 5
            test.extend(ordered[:count])
            dev = ordered[count:]
        else:
            dev = [row for row in rows if source_rows[row] < boundary]
            test.extend(row for row in rows if source_rows[row] >= boundary)
        if (len(dev) != pin["development_class_counts"][str(label)]
                or len(rows) - len(dev) != pin["test_class_counts"][str(label)]):
            raise ValueError(f"Unexpected {dataset} class counts")
        for i, row in enumerate(rank(dev, "fold", 43)):
            folds[(i + label) % FOLD_COUNT].append(row)
    return features[retained], targets, source_rows, sorted(test), [sorted(fold) for fold in folds]


def prepare_suite(source_dir, pins, suite, rust_binary=None):
    from sklearn import __version__
    import numpy as np

    if __version__ != "1.6.1":
        raise ValueError("CV assignments require scikit-learn 1.6.1")
    source_dir, pins, suite = Path(source_dir), Path(pins), Path(suite)
    pinned = load_pins(pins)
    if tuple(pinned) in (FINALIST_DATASETS, DIVERSITY_DATASETS, CROSS_RESTART_DATASETS, *GATED_COHORTS):
        raise ValueError("Finalist confirmation preparation requires separate reserved and holdout roots")
    distinct = tuple(pinned) == DISTINCT_DATASETS
    timed = tuple(pinned) == TIMED_DATASETS
    if (distinct or timed) != (rust_binary is not None):
        raise ValueError("A policy suite requires its pinned Rust binary")
    if any((suite / dataset).exists() for dataset in pinned) or (suite / "policy.json").exists():
        raise ValueError("Choose a fresh CV suite directory")
    policy = {}
    if distinct or timed:
        policy_bytes = json_bytes({**(TIMED_POLICY if timed else POLICY),
                                   "rust_binary_sha256": digest(rust_binary)}) + b"\n"
        suite.mkdir(parents=True, exist_ok=True)
        with (suite / "policy.json").open("xb") as file:
            file.write(policy_bytes)
        policy["policy_sha256"] = sha(policy_bytes)
    for dataset, pin in pinned.items():
        archive = source_dir / f"uci-{dataset}.zip"
        if digest(archive) != pin["archive_sha256"]:
            raise ValueError(f"Bad {dataset} archive fingerprint")
        groups = None
        source_metadata = {}
        assignment = {"dataset": dataset}
        if timed:
            features, targets, source_rows, test, folds = timed_data(archive, pin, dataset)
            sizes = pin["partition_sizes"]
            assignment["source_rows"] = source_rows
            source_metadata = {"source_row_ids": source_rows, **TIMED_SETTINGS}
        elif distinct:
            features, targets, groups, test, folds = numeric_data(archive, pin, dataset)
        else:
            loader = har_data if dataset == "har" else student_data
            features, targets, groups, test, folds = loader(archive, pin)
        dev = sorted(row for part in folds for row in part)
        pairs = validate_membership(folds, dev, test)
        if not timed:
            sizes = {"test": pin["test_rows"], "validation": pin["validation_sizes"]}
        if (sorted(dev + test) != list(range(len(targets))) or len(test) != sizes["test"]
                or list(map(len, folds)) != sizes["validation"]):
            raise ValueError(f"{dataset} partitions differ from the declared sizes or source rows")
        payload = json_bytes({**assignment, "test": test, "validation_folds": folds}) + b"\n"
        if (payload != (pins / pin["folds_file"]).read_bytes() or sha(payload) != pin["folds_sha256"]):
            raise ValueError(f"Recreated {dataset} fold assignments differ from the pins")
        n_classes = len(set(pin["class_map"].values())) if "class_map" in pin else 6
        if not np.isfinite(features).all() or len(np.unique(features, axis=0)) != len(features):
            raise ValueError(f"Found invalid or duplicate rows in {dataset}")
        for train, val in pairs:
            if set(targets[train]) != set(range(n_classes)) or set(targets[val]) != set(range(n_classes)):
                raise ValueError(f"Missing class in {dataset} fold")
            if groups is not None and set(groups[train]).intersection(groups[val]):
                raise ValueError("HAR subject crosses a development fold")
        path = write_sealed_split(suite / dataset, features, targets, {"development": dev, "test": test}, {
            "dataset": pin["title"], "dataset_id": dataset, "profile": CV_PROFILE,
            "source": pin["reference"], "license": "CC BY 4.0", "scikit_learn": __version__,
            "dataset_sha256": pin["archive_sha256"], "folds_sha256": sha(payload),
            "n_rows": len(targets), "n_classes": n_classes, "n_features": features.shape[1],
            **policy, **source_metadata,
        }, groups=groups)
        path.with_name("folds.json").write_bytes(payload)
        path.with_suffix(".sha256").write_text(digest(path) + "\n")
