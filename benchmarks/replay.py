"""Use the recorded 019–023 manifests in the relocated benchmark workspace."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE / "019-search-profile/workspace"
CARGO_INPUTS = {
    "Cargo.toml": "workspace.toml",
    "Cargo.lock": "Cargo.lock",
    "crates/irongolem/Cargo.toml": "irongolem.toml",
    "benchmarks/Cargo.toml": "benchmarks.toml",
}
RELOCATIONS = json.loads((HERE / "relocations.json").read_text())


def expected_hash(path, recorded):
    # Only translate a known pre-move source pin. Fresh runs pin the actual file.
    change = RELOCATIONS.get(path.relative_to(HERE.parent).as_posix())
    if change and change["recorded"] == recorded:
        return change["relocated"]
    return recorded


def original_sources():
    manifest = json.loads((HERE / "019-search-profile/data/environment.json").read_text())
    # The 019 manifest omits the benchmark package. Pin its manifest from 233c841.
    sources = {
        "benchmarks/Cargo.toml": "0bf84df9b5eb82d30ba13fb052bf9cd2cd1cbdd94b733e81ce29e3658089aa25",
    }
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

    shutil.copyfile(root / "rust-toolchain.toml", dest / "rust-toolchain.toml")
    for name in ("crates", "irongolem-tests", "benchmarks"):
        shutil.copytree(root / name, dest / name, ignore=exclude)
    for name, saved in CARGO_INPUTS.items():
        shutil.copyfile(WORKSPACE / saved, dest / name)

    # The 022 diagnostic can copy a workspace that was already restored by 023.
    history = "crates/irongolem/src/golem/optimisers/opt_history.rs"
    expected = original_sources()[history]
    if sha256((dest / history).read_bytes()).hexdigest() != expected:
        subprocess.run(
            ["git", "apply", "--no-index", "--reverse", str(WORKSPACE / "history.patch")],
            cwd=dest, check=True,
        )
        if sha256((dest / history).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Unexpected source {history}")
