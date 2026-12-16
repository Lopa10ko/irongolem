"""Rebuild Spec 020 comparisons in a temporary source copy.

Start at the final implementation, verify every stage against the measured
source hashes, and reverse one incremental patch at a time. Never modify
the caller's checkout. See quickstart.md for the full run and audit.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE.parent / "019-search-profile/data/environment.json"
STAGES = ("crossover", "mutation", "equality", "baseline")


def build(dest):
    original = json.loads(BASE.read_text())["source_sha256"]
    manifest = json.loads((HERE / "data/environment.json").read_text())
    dest.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for file in ("Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "examples/Cargo.toml",
                     "irongolem-tests/Cargo.toml", "examples/bench_custom.rs", "specs/019-search-profile/run.py",
                     "examples/fedot_pilot/main.rs", "irongolem-tests/tests/unit.rs"):
            (tmp/file).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT/file, tmp/file)
        shutil.copytree(ROOT / "crates", tmp / "crates")
        final = original | manifest["builds"]["crossover"]["changed"]
        paths = set(final)

        def verify(stage, expected):
            for name in paths:
                path = tmp / name
                actual = sha256(path.read_bytes()).hexdigest() if path.exists() else None
                if actual != expected.get(name):
                    raise ValueError(f"{stage} source mismatch in {name}")

        def compile_release(stage):
            subprocess.run(["cargo", "build", "--locked", "--release", "--target-dir", str(tmp / "target"),
                            "-p", "irongolem", "--features", "search-profile", "--example", "search_profile"],
                           cwd=tmp, check=True)
            shutil.copy2(tmp / "target/release/examples/search_profile", dest/stage)

        for stage in STAGES:
            verify(stage, original | manifest["builds"][stage]["changed"])
            compile_release(stage)
            if stage != "baseline":
                patch = HERE / "data/changes" / (stage + ".patch")
                subprocess.run(["git", "apply", "--no-index", "--reverse", str(patch)], cwd=tmp, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", required=True, type=Path)
    args = parser.parse_args()
    build(args.bin_dir.resolve())
