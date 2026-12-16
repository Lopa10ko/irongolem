"""Use the recorded 019–023 manifests in the relocated benchmark workspace."""
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
RELOCATIONS = json.loads((HERE / "relocations.json").read_text())


def expected_hash(path, recorded):
    # Only translate a known pre-move source pin. Fresh runs pin the actual file.
    change = RELOCATIONS.get(path.relative_to(HERE.parent).as_posix())
    if change and change["recorded"] == recorded:
        return change["relocated"]
    return recorded


def original_sources():
    manifest = json.loads((HERE / "019-search-profile/data/environment.json").read_text())
    sources = {}
    for name, value in manifest["source_sha256"].items():
        name = name.replace("crates/irongolem/examples/", "benchmarks/").replace("specs/", "benchmarks/")
        sources[name] = expected_hash(HERE.parent / name, value)
    return sources


def copy_workspace(dest):
    root = HERE.parent
    ignore = shutil.ignore_patterns("results", "__pycache__", "target", ".venv", ".git")

    def exclude(directory, names):
        skipped = ignore(directory, names)
        if Path(directory) == dest.parent:
            skipped.add(dest.name)
        return skipped

    for name in ("Cargo.toml", "Cargo.lock", "rust-toolchain.toml"):
        shutil.copyfile(root / name, dest / name)
    for name in ("crates", "irongolem-tests", "benchmarks"):
        shutil.copytree(root / name, dest / name, ignore=exclude)
