"""Audit the four interleaved release runs and produce a per-cell CSV.

Run from any directory. With no arguments read the archived compressed
streams. An optional directory argument reads fresh run.py output instead.
Use the unchanged Spec 019 audit for each build, then pair rows across
builds and compare work, trajectories and ordering to the original archive.
"""

import csv
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import runpy
from statistics import median
import subprocess
import sys
import tempfile

if not __debug__:
    raise SystemExit("Use Python with assertions enabled")

HERE = Path(__file__).resolve().parent
expected_hash = runpy.run_path(str(HERE.parent / "replay.py"))["expected_hash"]
BASE = HERE.parent / "019-search-profile"
DATA = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "data"
BUILDS = ("baseline", "equality", "mutation", "crossover")
ARMS = ("cpu_2", "cpu_8", "sync", "async")
GATE = json.loads((DATA / "parity.json").read_text())
assert GATE["original_sha256"] == sha256((BASE / "run.py").read_bytes()).hexdigest()
runner = HERE / "run.py"
assert sha256(runner.read_bytes()).hexdigest() == expected_hash(runner, GATE["runner_sha256"])
assert set(GATE["binaries"]) == set(BUILDS) and len(set(GATE["binaries"].values())) == 4

if len(sys.argv) == 1:
    manifest = json.loads((DATA / "environment.json").read_text())
    for name in BUILDS:
        assert manifest["builds"][name]["binary"] == GATE["binaries"][name]
    for path, digest in manifest["data_sha256"].items():
        assert sha256((DATA / path).read_bytes()).hexdigest() == digest, path


def read_stream(name, filename):
    path = DATA / name / filename
    raw = path.read_bytes() if path.exists() else gzip.decompress(path.with_suffix(".jsonl.gz").read_bytes())
    rows = list(map(json.loads, raw.splitlines()))
    archived = list(map(json.loads, (BASE / "data" / filename).read_text().splitlines()))
    assert len(rows) == len(archived)
    for i, (row, old) in enumerate(zip(rows, archived)):
        for key in ("cell", "order", "seed", "backend", "population", "length", "prime",
                    "trace", "batches", "hits", "submitted", "inherited", "failed", "requests",
                    "entries_before", "entries_after", "generations", "samples", "batch_limit"):
            assert row[key] == old[key], (name, filename, i, key)
        assert row["timings"]["score_digest"] == old["timings"]["score_digest"]
        assert row["build"] == name
        offset = row["cell"] + row["seed"] + ARMS.index(row["backend"])
        expected = (BUILDS.index(name) - offset) % 4
        assert row["build_order"] == expected and row["job"] == 4*i + expected
        assert row["elapsed_ns"] > 0
    return raw, rows


def load_build(name):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # Adapt our gate to the 019 reader only after checking both runner hashes.
        gate = dict(device=GATE["device"], runner_sha256=GATE["original_sha256"],
                    binary_sha256=GATE["binaries"][name], wrapper_sha256=GATE["runner_sha256"])
        (tmp / "parity.json").write_text(json.dumps(gate))
        for filename in ("preflight.jsonl", "matrix.jsonl"):
            raw, rows = read_stream(name, filename)
            (tmp / filename).write_bytes(raw)
        output = subprocess.check_output([sys.executable, str(BASE / "audit.py"), str(tmp)], text=True)
    table = list(csv.DictReader(io.StringIO(output)))
    assert len(table) == 72
    return table, {(r["cell"], r["backend"], r["seed"]): r for r in rows if not r["warmup"]}


def compare(current, previous, prefix):
    old = [r["elapsed_ns"] for r in previous]
    new = [r["elapsed_ns"] for r in current]
    wins = sum(x < y for x, y in zip(new, old))
    return {
        prefix + "paired_speedup": round(median(y/x for x, y in zip(new, old)), 6),
        prefix + "paired_saved_ms": round(median(y-x for x, y in zip(new, old))/1e6, 6),
        prefix + "wins": wins,
        prefix + "consistent": int(median(new) < median(old) and wins >= 4),
    }


def main():
    variants = [load_build(name) for name in BUILDS]
    records = []
    for i in range(72):
        cell, arm = divmod(i, 4)
        paired = [[trial[cell, ARMS[arm], seed] for seed in range(1, 6)] for _, trial in variants]
        for j, (table, _) in enumerate(variants):
            assert table[i]["backend"] == ARMS[arm]
            prior = max(j-1, 0)
            records.append(dict(build=BUILDS[j], **table[i],
                                **compare(paired[j], paired[prior], "step_"),
                                **compare(paired[j], paired[0], "overall_")))
    writer = csv.DictWriter(sys.stdout, fieldnames=records[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)


if __name__ == "__main__":
    main()
