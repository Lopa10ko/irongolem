import csv
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

from frozen_data import digest, json_bytes, write_sealed_split

PIN_DIR = Path(__file__).resolve().parents[2] / "specs/004-cv-winner-selection/data"
SOURCES_SHA256 = "755cb86615a550052c9586d465c7e94f5bfa4e4aeb22da7fb7dde453e18b62b1"
CATALOGUE_SHA256 = "bd0afb95942f9339d20b9603f7fb3e3520710ae6890ffc6b602f54f15baf5092"
DATASETS = ("har", "students")
CV_PROFILE = "branching_cv"
FOLD_COUNT = 5
FIT_BUDGET = 300
HAR_SIGNALS = ("total_acc_x", "total_acc_y", "total_acc_z", "body_gyro_x", "body_gyro_y", "body_gyro_z")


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
    contents = (Path(directory) / "sources.json").read_bytes()
    if sha(contents) != SOURCES_SHA256:
        raise ValueError("CV source pins changed")
    return json.loads(contents)


def validate_membership(folds, development, test):
    if (len(folds) != FOLD_COUNT or any(not part or part != sorted(set(part)) for part in folds)
            or sorted(row for part in folds for row in part) != development
            or set(development).intersection(test)):
        raise ValueError("CV validation folds must partition development without test rows")
    dev = set(development)
    return [(sorted(dev.difference(part)), part) for part in folds]


def cv_folds(frozen, path, pins_dir=PIN_DIR):
    manifest = frozen.manifest
    dataset = manifest["dataset_id"]
    pin = load_pins(pins_dir)[dataset]
    contents = Path(path).read_bytes()
    if (sha(contents) != pin["folds_sha256"] or manifest["folds_sha256"] != pin["folds_sha256"]
            or manifest["dataset_sha256"] != pin["archive_sha256"] or manifest["profile"] != CV_PROFILE):
        raise ValueError("CV source or fold fingerprints differ from the pins")
    assignment = json.loads(contents)
    splits = manifest["splits"]
    if (assignment["dataset"] != dataset or assignment["test"] != splits["test"]
            or sorted(splits["development"] + splits["test"]) != list(range(manifest["n_rows"]))):
        raise ValueError("CV split does not match the pinned rows")
    return validate_membership(assignment["validation_folds"], splits["development"], splits["test"])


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


def prepare_suite(source_dir, pins, suite):
    from sklearn import __version__
    import numpy as np

    if __version__ != "1.6.1":
        raise ValueError("CV assignments require scikit-learn 1.6.1")
    source_dir, pins, suite = Path(source_dir), Path(pins), Path(suite)
    pinned = load_pins(pins)
    if any((suite / dataset).exists() for dataset in DATASETS):
        raise ValueError("Choose a fresh CV suite directory")
    for dataset, loader in (("har", har_data), ("students", student_data)):
        pin = pinned[dataset]
        archive = source_dir / f"uci-{dataset}.zip"
        if digest(archive) != pin["archive_sha256"]:
            raise ValueError(f"Bad {dataset} archive fingerprint")
        features, targets, groups, test, folds = loader(archive, pin)
        dev = sorted(row for part in folds for row in part)
        pairs = validate_membership(folds, dev, test)
        payload = json_bytes({"dataset": dataset, "test": test, "validation_folds": folds}) + b"\n"
        if (payload != (pins / pin["folds_file"]).read_bytes() or sha(payload) != pin["folds_sha256"]):
            raise ValueError(f"Recreated {dataset} fold assignments differ from the pins")
        n_classes = 6 if dataset == "har" else 3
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
        }, groups=groups)
        path.with_name("folds.json").write_bytes(payload)
        path.with_suffix(".sha256").write_text(digest(path) + "\n")
