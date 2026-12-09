import argparse
import hashlib
import io
import json
import time
from pathlib import Path
from zipfile import ZipFile


class FrozenSplit:
    def __init__(self, path):
        from sklearn import __version__

        self.path = Path(path)
        payload = self.path.read_bytes()
        self.manifest = json.loads(payload)
        if self.manifest["scikit_learn"] != __version__:
            raise ValueError("Frozen split and current scikit-learn versions differ")
        self.manifest["frozen_split_sha256"] = hashlib.sha256(payload).hexdigest()

    def partition(self, name):
        import numpy as np

        splits = self.manifest["splits"]
        rows = sorted(splits["train"] + splits["validation"]) if name == "development" else splits["test"]
        digest = self.manifest["partition_sha256"][name]
        payload = self.path.with_name(f"{name}.npz").read_bytes()
        if hashlib.sha256(payload).hexdigest() != digest:
            raise ValueError(f"{name} partition does not match the frozen split")
        with np.load(io.BytesIO(payload), allow_pickle=False) as arrays:
            features, targets = arrays["features"], arrays["targets"]
            if (not np.array_equal(arrays["rows"], rows)
                    or features.shape != (len(rows), self.manifest["n_features"])
                    or targets.shape != (len(rows),)):
                raise ValueError(f"Unexpected {name} row IDs or array shapes")
            return features, targets

    def development(self):
        import numpy as np

        manifest = self.manifest
        splits = manifest["splits"]
        rows = sorted(splits["train"] + splits["validation"])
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-bean-archive", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    print(freeze_dry_bean(args.dry_bean_archive, args.output_dir))
