"""Verify the Spec 023 tree and restore the Spec 022 sources in a new directory."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = HERE / "data"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def manifest(name):
    return json.loads((HERE.parent / name / "data/environment.json").read_text())


def verify(root, expected):
    for name, value in expected.items():
        if digest(root / name) != value:
            raise ValueError(f"Unexpected source {name}")


def snapshot(dest):
    expected = manifest("019-search-profile")["source_sha256"]
    expected.update(manifest("020-graph-equality")["builds"]["crossover"]["changed"])
    for stage in ("021-indexed-mutation", "022-allocation-reuse"):
        expected.update(manifest(stage)["changed"])
    current = manifest(HERE.name)
    patch = DATA / "structural.patch"
    if digest(patch) != current["sha256"][patch.name]:
        raise ValueError("Unexpected operator patch")
    dest.mkdir(parents=True, exist_ok=False)
    for name in ("crates", "irongolem-tests"):
        shutil.copytree(ROOT / name, dest / name)
    for file in ("Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "examples/Cargo.toml",
                 "examples/bench_custom.rs", "examples/fedot_pilot/main.rs",
                 "specs/019-search-profile/run.py"):
        (dest/file).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT/file, dest/file)
    verify(dest, expected | current["changed"])
    return expected


def revert(dest, expected):
    subprocess.run(["git", "apply", "--no-index", "--reverse", str(DATA / "structural.patch")],
                   cwd=dest, check=True, env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(dest.parent)))
    verify(dest, expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    target = parser.parse_args().dest.resolve()
    revert(target, snapshot(target))
    for spec in ("014-native-multi-objective", "019-search-profile", "020-graph-equality", "021-indexed-mutation", "022-allocation-reuse"):
        shutil.copytree(HERE.parent / spec, target / "specs" / spec, dirs_exist_ok=True)
