"""Rebuild the two profiled releases with identical structural fixtures in temporary copies."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from instrument import instrument
from restore import HERE, digest, snapshot, revert


def build(dest):
    dest.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as work:
        for arm in ("022", "023"):
            root = Path(work) / arm
            expected = snapshot(root)
            if arm == "022":
                revert(root, expected)
            instrument(root)
            subprocess.run(["git", "apply", "--no-index", "-p4", "--directory=benchmarks",
                            str(HERE / "workload.patch")], cwd=root,
                           env=dict(os.environ, GIT_CEILING_DIRECTORIES=work), check=True)
            fixture = root / "benchmarks/search_profile/apple"
            shutil.copyfile(HERE / "scoring.rs", fixture / "scoring.rs")
            flags = ["--locked", "--release", "--offline", "-p", "irongolem",
                     "--features", "search-profile", "--example", "search_profile"]
            for command in ("test", "build"):
                subprocess.run(["cargo", command, *flags], cwd=root, check=True)
            binary = dest / arm
            shutil.copy2(root / "target/release/examples/search_profile", binary)
            print(arm, digest(binary), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", required=True, type=Path)
    build(parser.parse_args().bin_dir.resolve())
