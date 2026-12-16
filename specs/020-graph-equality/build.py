"""Rebuild Spec 020, 021 or 022 comparisons in a temporary source copy.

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


def build(dest, compare_indexed=False, compare_reuse=False):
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

        # Verify and roll back later stages in the temporary copy only.
        layers = []
        expected = final
        graph = tmp / "crates/irongolem/src/golem/dag/linked_graph"
        for directory, name, present, selected in (
            ("021-indexed-mutation", "indexed", (graph / "indexed.rs").exists(), compare_indexed),
            ("022-allocation-reuse", "reuse", (graph / "children.rs").exists(), compare_reuse),
            ("023-structural-variation", "structural",
             "fn replace_with_copy(" in graph.with_suffix(".rs").read_text(), False),
        ):
            if not selected and not present:
                continue
            data = HERE.parent / directory / "data"
            layer = json.loads((data / "environment.json").read_text())
            patch = data / (name + ".patch")
            if sha256(patch.read_bytes()).hexdigest() != layer["sha256"][patch.name]:
                raise ValueError(f"{name} patch mismatch")
            paths.update(layer["changed"])
            layers.append((name, patch, selected, expected))
            expected = expected | layer["changed"]
        for name, patch, selected, prior in reversed(layers):
            verify(name, expected)
            if selected:
                compile_release(name)
            subprocess.run(["git", "apply", "--no-index", "--reverse", str(patch)], cwd=tmp, check=True)
            expected = prior
            if selected:
                verify("baseline", expected)
                compile_release("baseline")
                return

        for stage in STAGES:
            verify(stage, original | manifest["builds"][stage]["changed"])
            compile_release(stage)
            if stage != "baseline":
                patch = HERE / "data/changes" / (stage + ".patch")
                subprocess.run(["git", "apply", "--no-index", "--reverse", str(patch)], cwd=tmp, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--compare-indexed", action="store_true",
                        help="Build Spec 021 and its final Spec 020 control only")
    mode.add_argument("--compare-reuse", action="store_true",
                      help="Build Spec 022 and its Spec 021 control only")
    args = parser.parse_args()
    build(args.bin_dir.resolve(), args.compare_indexed, args.compare_reuse)
