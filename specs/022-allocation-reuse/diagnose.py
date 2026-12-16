"""Count Rust allocations in a separate, temporary build of the 512-individual search."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE.parent / "021-indexed-mutation"
PREVIOUS = runpy.run_path(str(BASE / "run.py"))


def inject(path, marker, replacement):
    source = path.read_text()
    if source.count(marker) != 1:
        raise ValueError(f"Expected one {marker!r} in {path}")
    path.write_text(source.replace(marker, replacement))


def instrument(tmp):
    src = tmp / "crates/irongolem/src"
    shutil.copyfile(HERE / "allocations.rs", src / "allocations.rs")
    inject(src / "lib.rs", "pub mod golem;", "pub mod allocations;\npub mod golem;")
    ops = src / "golem/optimisers"
    mutation = ops / "genetic/operators/mutation.rs"
    graph = src / "golem/dag/linked_graph/indexed.rs"
    inject(mutation, "let dag = profile_step!", "let index_scope = crate::allocations::enter(1); let dag = profile_step!")
    inject(mutation, "let exchange = profile_step!", "drop(index_scope); let exchange_scope = crate::allocations::enter(2); let exchange = profile_step!")
    inject(mutation, "let mut candidate = GraphDelegate::empty();",
           "drop(exchange_scope); let _nodes = crate::allocations::enter(3); let mut candidate = GraphDelegate::empty();")
    inject(graph, "let mut children_index =", "let _links = crate::allocations::enter(4); let mut children_index =")
    restore = "ind.graph = Arc::new(adapter.restore_graph(ind.graph.clone()));"
    inject(ops / "evaluation/batch.rs", restore, "{ let _restore = crate::allocations::enter(6); " + restore + " }")
    history = ops / "populational_optimizer.rs"
    inject(history, "history.add_to_history(next_population.clone(),",
           "let _record = crate::allocations::enter(5); history.add_to_history(next_population.clone(),")
    inject(history, "self.population = Some(next_population);",
           'self.population = Some(next_population); crate::allocations::sample("recorded");')
    search = tmp / "crates/irongolem/examples/search_profile/apple.rs"
    # Initialize the process-wide stateless verifier outside the search allocation sites.
    inject(search, "let setup = Instant::now();", "drop(irongolem::golem::optimisers::default_graph_verifier()); let setup = Instant::now();")
    init = "let mut opt = case.optimizer(&obj, STEPS);"
    inject(search, init, "let initial_scope = irongolem::allocations::enter(7); " + init + " drop(initial_scope);")
    inject(search, "let after = snapshot()?;", 'irongolem::allocations::sample("returned"); let after = snapshot()?;')
    inject(search, "drop(front);", '''drop(front);
        drop(opt.populational.base.history.take());
        irongolem::allocations::sample("history_released");''')
    inject(search, "let released = snapshot()?;", 'irongolem::allocations::sample("optimizer_released"); let released = snapshot()?;')
    inject(search, "let empty = snapshot()?;", 'irongolem::allocations::sample("cache_released"); let empty = snapshot()?;')


def verify(samples):
    if [v["boundary"] for v in samples] != ["recorded"] * 8 + [
        "returned", "history_released", "optimizer_released", "cache_released"
    ]:
        raise ValueError("Missing or unexpected allocation samples")
    for name in ("index", "exchange", "nodes", "links", "history", "restore", "initial"):
        series = [v["sites"][name] for v in samples]
        if not all(0 <= v["live"] <= v["peak"] <= v["allocated"] for v in series):
            raise ValueError(f"Inconsistent byte counts at {name}")
        if series[-1]["live"] or not sum(series[-1]["counts_by_size"]):
            raise ValueError(f"Unreleased or unused site {name}: {series[-1]}")
        if any(a["allocated"] > b["allocated"] for a, b in zip(series, series[1:])):
            raise ValueError("Allocation counter decreased")


def diagnose(version):
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        for file in ("Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "examples/Cargo.toml",
                     "irongolem-tests/Cargo.toml", "examples/bench_custom.rs", "specs/019-search-profile/run.py",
                     "examples/fedot_pilot/main.rs", "irongolem-tests/tests/unit.rs"):
            (tmp/file).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT/file, tmp/file)
        shutil.copytree(ROOT / "crates", tmp / "crates")
        expected = json.loads((HERE.parent/"019-search-profile/data/environment.json").read_text())["source_sha256"]
        expected.update(json.loads((HERE.parent/"020-graph-equality/data/environment.json").read_text())["builds"]["crossover"]["changed"])
        expected.update(json.loads((BASE/"data/environment.json").read_text())["changed"])
        patch = HERE / "data/reuse.patch"
        if patch.exists() and version == "baseline":
            subprocess.run(["git", "apply", "--no-index", "--reverse", str(patch)], cwd=tmp, check=True)
        if version == "reuse":
            expected.update(json.loads((HERE / "data/environment.json").read_text())["changed"])
        for name, value in expected.items():
            if sha256((tmp / name).read_bytes()).hexdigest() != value:
                raise ValueError(f"Source mismatch in {name}")
        instrument(tmp)
        subprocess.run(["cargo", "build", "--release", "--locked", "--target-dir", str(tmp/"target"),
                        "-p", "irongolem", "--features", "search-profile", "--example", "search_profile"],
                       cwd=tmp, check=True)
        binary = tmp / "target/release/examples/search_profile"
        result = subprocess.run([binary, "cpu_8", "0", "512", "16", "0", "1"],
                                cwd=tmp, capture_output=True, check=True, text=True)
        row = json.loads(result.stdout)
        samples = list(map(json.loads, result.stderr.splitlines()))
        verify(samples)
        PREVIOUS["ORIGINAL"]["validate"](row, (512, 16, 0, 1), "cpu_8", 0)
        with gzip.open(BASE / "data/indexed/matrix.jsonl.gz") as stream:
            ref = next(x for x in map(json.loads, stream) if x["cell"] == 15 and
                       x["seed"] == 1 and x["backend"] == "cpu_8")
        if not PREVIOUS["PREVIOUS"]["equivalent"](row, ref):
            raise ValueError("Diagnostic search differs from 021")
        return dict(build=version, binary_sha256=sha256(binary.read_bytes()).hexdigest(),
                    backend="cpu_8", population=512, length=16, seed=1, prime=0,
                    trace=row["trace"], score_digest=row["timings"]["score_digest"], samples=samples)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", choices=("baseline", "reuse"))
    print(json.dumps(diagnose(parser.parse_args().version), indent=2))
