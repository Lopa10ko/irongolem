import argparse
import hashlib
import io
import json
import time
from importlib.metadata import version
from pathlib import Path
from zipfile import ZipFile

STEEL_DATASET = "UCI Steel Plates Faults"
STEEL_DATA_SHA256 = "08994f5b0185a8e6cc22afe9910fd36834990fb1ca30852ed79012a832fbff55"
STEEL_SPLITS = {
    1: ({"test": 42, "validation": 43}, "3a2b074a48033af17a56167f8aaf1f9dcab4ab53536ae4d3a8d3a058d53ba8fc"),
    2: ({"test": 44, "validation": 45}, "f35cf0edc71157ad153cb940aabe997e5b0cbbff02ea19d3bc8e1c3156f5d58e"),
}
STEEL_SOURCE = "https://doi.org/10.24432/C5J88N"
OPTDIGITS_DATASET = "UCI Optical Recognition of Handwritten Digits"
OPTDIGITS_DATA_SHA256 = "ff5bdca1a597fde4361854eeec741dc671a97633a1de46f1ac23fc173f95306b"
OPTDIGITS_SPLIT_SEEDS = {"test": None, "validation": 43}
OPTDIGITS_SPLIT_SHA256 = "fe67ef208302f2c43797c6bd15628ca0382b5ca2e62b6ba4132044024537a7f2"

BRANCHING_DATASETS = {
    STEEL_DATASET: (STEEL_DATA_SHA256, tuple(STEEL_SPLITS.values())),
    OPTDIGITS_DATASET: (OPTDIGITS_DATA_SHA256, ((OPTDIGITS_SPLIT_SEEDS, OPTDIGITS_SPLIT_SHA256),)),
}


def json_bytes(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def development_rows(splits):
    if "development" in splits:
        return splits["development"]
    return sorted(splits["train"] + splits["validation"])


def read_partition(path, name, expected_hash, rows, feature_count):
    import numpy as np

    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != expected_hash:
        raise ValueError(f"{name} partition does not match the frozen split")
    with np.load(io.BytesIO(payload), allow_pickle=False) as arrays:
        features, targets = arrays["features"], arrays["targets"]
        if (not np.array_equal(arrays["rows"], rows) or features.shape != (len(rows), feature_count)
                or targets.shape != (len(rows),)):
            raise ValueError(f"Unexpected {name} row IDs or array shapes")
        return features, targets


def retained_source_rows(features, source_labels, boundary=None):
    import numpy as np

    if not np.isfinite(features).all():
        raise ValueError("Source predictors must be finite")
    _, retained, groups = np.unique(features, axis=0, return_index=True, return_inverse=True)
    first = retained[groups.reshape(-1)]
    if not np.array_equal(source_labels[first], source_labels):
        raise ValueError("Identical source predictors have conflicting original labels")
    if boundary is not None and not np.array_equal(first < boundary, np.arange(len(features)) < boundary):
        raise ValueError("Identical source predictors cross the official partition")
    return np.sort(retained)


class FrozenSplit:
    def __init__(self, path):
        self.path = Path(path)
        payload = self.path.read_bytes()
        self.manifest = json.loads(payload)
        if self.manifest["scikit_learn"] != version("scikit-learn"):
            raise ValueError("Frozen split and current scikit-learn versions differ")
        self.manifest["frozen_split_sha256"] = hashlib.sha256(payload).hexdigest()

    def partition(self, name):
        # The finalist evaluator can only use the measured search file.
        if name not in ("development", "test") or (
                name == "test" and "confirmation" in self.manifest["splits"]):
            raise ValueError(f"Unknown local partition {name}")
        splits = self.manifest["splits"]
        rows = development_rows(splits) if name == "development" else splits["test"]
        return read_partition(self.path.with_name(f"{name}.npz"), name,
                              self.manifest["partition_sha256"][name], rows, self.manifest["n_features"])

    def development(self):
        import numpy as np

        manifest = self.manifest
        splits = manifest["splits"]
        rows = development_rows(splits)
        fit_features, fit_targets = self.partition("development")
        features = np.full((manifest["n_rows"], manifest["n_features"]), np.nan)
        targets = np.full(manifest["n_rows"], -1, dtype=np.int64)
        features[rows] = fit_features
        targets[rows] = fit_targets
        return features, targets


def freeze_dry_bean(archive_path, destination):
    import numpy as np
    from scipy.io import arff
    from sklearn import __version__
    from sklearn.model_selection import train_test_split

    if __version__ != "1.6.1":
        raise ValueError(f"Expected scikit-learn 1.6.1, got {__version__}")
    payload = archive_path.read_bytes()
    with ZipFile(io.BytesIO(payload)) as archive:
        (member,) = [name for name in archive.namelist() if name.endswith("/Dry_Bean_Dataset.arff")]
        rows, _ = arff.loadarff(io.StringIO(archive.read(member).decode("utf-8-sig")))
    names = list(rows.dtype.names)
    features = np.column_stack([rows[name] for name in names[:-1]]).astype("<f8")
    classes, targets = np.unique(rows[names[-1]], return_inverse=True)
    if features.shape != (13611, 16) or len(classes) != 7 or not np.isfinite(features).all():
        raise ValueError("Unexpected Dry Bean dimensions, classes or missing features")

    _, retained, groups = np.unique(features, axis=0, return_index=True, return_inverse=True)
    if not np.array_equal(targets[retained][groups.reshape(-1)], targets):
        raise ValueError("Identical feature rows have conflicting classes")
    retained.sort()
    features, targets = features[retained], targets[retained].astype("<i8")
    fingerprint = hashlib.sha256(features.tobytes())
    fingerprint.update(targets.tobytes())
    pool, test = train_test_split(np.arange(len(targets)), test_size=0.2, random_state=42, stratify=targets)
    train, validation = train_test_split(pool, test_size=0.25, random_state=43, stratify=targets[pool])
    splits = {name: sorted(indices.tolist()) for name, indices in (
        ("train", train), ("validation", validation), ("test", test),
    )}
    development = sorted(splits["train"] + splits["validation"])
    destination.mkdir(parents=True, exist_ok=False)
    digests = {}
    for name, ids in (("development", development), ("test", splits["test"])):
        path = destination / f"{name}.npz"
        np.savez_compressed(path, rows=np.asarray(ids), features=features[ids], targets=targets[ids])
        digests[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest = {
        "dataset": "UCI Dry Bean",
        "source": "https://doi.org/10.24432/C50S4B",
        "source_credit": "Murat Koklu and Ilker Ali Ozkan, Dry Bean, UCI Machine Learning Repository",
        "license": "CC BY 4.0",
        "source_archive_sha256": hashlib.sha256(payload).hexdigest(),
        "dataset_sha256": fingerprint.hexdigest(),
        "scikit_learn": __version__,
        "n_rows": len(targets),
        "n_features": len(names) - 1,
        "n_classes": len(classes),
        "features": names[:-1],
        "classes": [value.decode("ascii") for value in classes],
        "duplicate_rows_removed": len(rows) - len(retained),
        "source_row_ids": retained.tolist(),
        "split_seeds": {"test": 42, "validation": 43},
        "splits": splits,
        "partition_sha256": digests,
        "frozen_at_unix_ns": time.time_ns(),
    }
    manifest_path = destination / "split.json"
    manifest_path.write_text(json.dumps(manifest, separators=(",", ":")) + "\n")
    return manifest_path


def freeze_steel(archive_path, destination, *, split_number=1):
    import numpy as np
    from sklearn import __version__
    from sklearn.model_selection import train_test_split

    if __version__ != "1.6.1":
        raise ValueError(f"Expected scikit-learn 1.6.1, got {__version__}")
    with ZipFile(archive_path) as archive:
        raw = archive.read("Faults.NNA")
    if hashlib.sha256(raw).hexdigest() != STEEL_DATA_SHA256:
        raise ValueError("Steel Plates source fingerprint differs from the specification")
    data = np.loadtxt(io.BytesIO(raw))
    features, flags = data[:, :27], data[:, 27:]
    if (data.shape != (1941, 34) or not np.isfinite(data).all()
            or not np.isin(flags, (0, 1)).all() or not (flags.sum(axis=1) == 1).all()
            or len(np.unique(features, axis=0)) != len(data)):
        raise ValueError("Unexpected Steel Plates schema or duplicate features")
    labels = flags.argmax(axis=1)
    seeds, expected_split_hash = STEEL_SPLITS[split_number]
    pool, test = train_test_split(np.arange(len(data)), test_size=0.2, random_state=seeds["test"], stratify=labels)
    train, validation = train_test_split(pool, test_size=0.25, random_state=seeds["validation"], stratify=labels[pool])
    splits = {key: sorted(rows.tolist()) for key, rows in zip(("train", "validation", "test"),
                                                           (train, validation, test), strict=True)}
    split_hash = hashlib.sha256(json_bytes(splits)).hexdigest()
    if split_hash != expected_split_hash:
        raise ValueError("Steel Plates row assignments differ from the specification")
    return write_sealed_split(destination, features, labels, splits, {
        "dataset": STEEL_DATASET, "source": STEEL_SOURCE,
        "source_credit": "M Buscema, S Terzi and W Tastle, UCI Machine Learning Repository",
        "license": "CC BY 4.0", "source_archive_sha256": digest(archive_path),
        "dataset_sha256": STEEL_DATA_SHA256, "split_sha256": split_hash,
        "scikit_learn": __version__, "n_rows": 1941, "n_features": 27, "n_classes": 7,
        "classes": ["Pastry", "Z_Scratch", "K_Scatch", "Stains", "Dirtiness", "Bumps", "Other_Faults"],
        "split_seeds": seeds,
    })


def freeze_optdigits(archive_path, destination):
    import numpy as np
    from sklearn import __version__
    from sklearn.model_selection import train_test_split

    if __version__ != "1.6.1":
        raise ValueError(f"Expected scikit-learn 1.6.1, got {__version__}")
    with ZipFile(archive_path) as archive:
        train_raw, test_raw = (archive.read(name) for name in ("optdigits.tra", "optdigits.tes"))
    if hashlib.sha256(train_raw + test_raw).hexdigest() != OPTDIGITS_DATA_SHA256:
        raise ValueError("Optical Digits source fingerprint differs from the specification")
    train_data, test_data = (np.loadtxt(io.BytesIO(raw), delimiter=",", dtype=np.int64)
                             for raw in (train_raw, test_raw))
    if train_data.shape != (3823, 65) or test_data.shape != (1797, 65):
        raise ValueError("Unexpected Optical Digits input dimensions")
    data = np.vstack((train_data, test_data))
    features, labels = data[:, :-1], data[:, -1]
    if (not ((features >= 0) & (features <= 16)).all() or set(labels) != set(range(10))
            or len(np.unique(features, axis=0)) != len(data)):
        raise ValueError("Unexpected Optical Digits feature ranges, classes or duplicate features")
    train, validation = train_test_split(
        np.arange(len(train_data)), test_size=0.25, random_state=OPTDIGITS_SPLIT_SEEDS["validation"],
        stratify=train_data[:, -1],
    )
    splits = {"train": sorted(train.tolist()), "validation": sorted(validation.tolist()),
              "test": list(range(len(train_data), len(data)))}
    split_hash = hashlib.sha256(json_bytes(splits)).hexdigest()
    if split_hash != OPTDIGITS_SPLIT_SHA256:
        raise ValueError("Optical Digits row assignments differ from the specification")
    return write_sealed_split(destination, features, labels, splits, {
        "dataset": OPTDIGITS_DATASET, "source": "https://doi.org/10.24432/C50P49",
        "source_credit": "E. Alpaydin and C. Kaynak, UCI Machine Learning Repository",
        "license": "CC BY 4.0", "source_archive_sha256": digest(archive_path),
        "dataset_sha256": OPTDIGITS_DATA_SHA256, "split_sha256": split_hash,
        "scikit_learn": __version__, "n_rows": len(data), "n_features": 64, "n_classes": 10,
        "classes": list(range(10)), "split_seeds": OPTDIGITS_SPLIT_SEEDS,
    })


def write_sealed_split(destination, features, labels, splits, metadata, *, groups=None,
                       reserve=None, holdout=None):
    import numpy as np

    n_classes = metadata["n_classes"]
    for rows in splits.values():
        if set(labels[rows]) != set(range(n_classes)):
            raise ValueError("A frozen partition has missing classes")

    development = destination / "development"
    sealed = holdout if holdout is not None else destination / "sealed"
    if (reserve is not None) != ("confirmation" in splits):
        raise ValueError("An external reserve path must accompany the confirmation rows")
    output_paths = [development, sealed] + ([reserve] if reserve is not None else [])
    if any(path.exists() for path in output_paths):
        raise ValueError("Choose a fresh output directory for the frozen split")
    for path in output_paths:
        path.mkdir(parents=True)
    dev_ids = development_rows(splits)
    test_ids = splits["test"]
    dev_path = development / "development.npz"
    feature_path, label_path = sealed / "test-features.npz", sealed / "test-labels.npz"
    np.savez_compressed(dev_path, rows=np.asarray(dev_ids), features=features[dev_ids], targets=labels[dev_ids])
    np.savez_compressed(feature_path, rows=np.asarray(test_ids), features=features[test_ids])
    groups_field = {} if groups is None else {"groups": groups[test_ids]}
    np.savez_compressed(label_path, rows=np.asarray(test_ids), targets=labels[test_ids], **groups_field)
    partition_hashes = {"development": digest(dev_path), "test_features": digest(feature_path),
                        "test_labels": digest(label_path)}
    if reserve is not None:
        reserve_path = reserve / "confirmation.npz"
        reserve_ids = splits["confirmation"]
        np.savez_compressed(reserve_path, rows=np.asarray(reserve_ids), features=features[reserve_ids],
                            targets=labels[reserve_ids])
        partition_hashes["confirmation"] = digest(reserve_path)
    manifest_path = development / "split.json"
    manifest_path.write_bytes(json_bytes({
        **metadata,
        "partition_sha256": partition_hashes,
        "splits": splits,
        "class_counts": {key: np.bincount(labels[rows], minlength=n_classes).tolist() for key, rows in splits.items()},
        "frozen_at_unix_ns": time.time_ns(),
    }) + b"\n")
    return manifest_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-bean-archive", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    print(freeze_dry_bean(args.dry_bean_archive, args.output_dir))
