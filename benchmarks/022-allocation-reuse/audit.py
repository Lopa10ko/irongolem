"""Verify the interleaved streams and write one CSV row per paired setting."""
import argparse
import csv
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
from statistics import median
import runpy
import subprocess
import sys
import tempfile

if not __debug__:
    raise SystemExit("Run with assertions enabled")

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "021-indexed-mutation"
PREVIOUS = runpy.run_path(str(BASE / "audit.py"))
paired = PREVIOUS["paired"]
summarize = PREVIOUS["summarize"]
ORIGINAL = HERE.parent / "019-search-profile"
ARMS = ("cpu_2", "cpu_8", "sync", "async")
BUILDS = ("baseline", "reuse")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_files(data):
    gate = json.loads((data / "parity.json").read_text())
    assert set(gate["binaries"]) == set(BUILDS) and len(set(gate["binaries"].values())) == 2
    if data.resolve() == HERE / "data":
        env = json.loads((data / "environment.json").read_text())
        assert env["builds"] == gate["binaries"] and env["device"] == gate["device"]
        assert env["baseline_manifest"] == digest(BASE / "data/environment.json")
        assert env["builds"]["baseline"] == json.loads(
            (BASE / "data/parity.json").read_text())["binaries"]["indexed"]
        for file, value in env["sha256"].items():
            if file.endswith((".json", ".gz")):
                assert digest(data / file) == value, file
    else:
        for directory in (HERE, BASE, PREVIOUS["BASE"], ORIGINAL):
            assert digest(directory / "run.py") == gate["runners"][directory.name]
    return gate


def read_stream(data, build, filename):
    path = data / build / filename
    raw = path.read_bytes() if path.exists() else gzip.decompress(path.with_suffix(".jsonl.gz").read_bytes())
    rows = list(map(json.loads, raw.splitlines()))
    archived = BASE / "data/indexed" / (filename + ".gz")
    hashes = json.loads((BASE / "data/environment.json").read_text())["sha256"]
    assert digest(archived) == hashes["indexed/" + archived.name]
    with gzip.open(archived, "rt") as source:
        for i, (row, old) in enumerate(zip(rows, map(json.loads, source), strict=True)):
            for key in ("cell", "order", "seed", "warmup", "backend", "population", "length",
                        "prime", "trace", "batches", "hits", "submitted", "inherited", "failed",
                        "requests", "entries_before", "entries_after", "generations", "samples", "batch_limit"):
                assert row[key] == old[key], (build, filename, i, key)
            assert row["timings"]["score_digest"] == old["timings"]["score_digest"]
            for key in ("groups", "limit", "dispatches", "pairs"):
                assert row["gpu"][key] == old["gpu"][key]
            offset = row["cell"] + row["seed"] + ARMS.index(row["backend"])
            expected = (BUILDS.index(build) - offset) % 2
            assert row["build"] == build and row["build_order"] == expected
            assert row["job"] == 2*i + expected and row["elapsed_ns"] > 0
    return raw, rows


def load(data, build, gate):
    # Reuse 019's independent timing partitions, memory limits and trajectory checks.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        local = dict(device=gate["device"], binary_sha256=gate["binaries"][build],
                     runner_sha256=gate["runners"][ORIGINAL.name])
        (tmp / "parity.json").write_text(json.dumps(local))
        for filename in ("preflight.jsonl", "matrix.jsonl"):
            raw, rows = read_stream(data, build, filename)
            (tmp / filename).write_bytes(raw)
        output = subprocess.check_output([sys.executable, str(ORIGINAL / "audit.py"), str(tmp)], text=True)
    table = list(csv.DictReader(io.StringIO(output)))
    measured = {(r["cell"], r["backend"], r["seed"]): r for r in rows if not r["warmup"]}
    assert len(table) == 72 and len(measured) == 360
    assert sum(r["build_order"] for r in measured.values()) == 180
    return table, measured


def verify_allocations(samples):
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


def check_allocations(data, reference):
    for build in BUILDS:
        row = json.loads((data / f"allocations-{build}.json").read_text())
        assert row["build"] == build
        assert row["trace"] == reference["trace"]
        assert row["score_digest"] == reference["timings"]["score_digest"]
        assert all(row[k] == reference[k] for k in ("population", "length", "prime", "backend", "seed"))
        verify_allocations(row["samples"])


def report(before, after, keys):
    a, b = [[source[k] for k in keys] for source in (before, after)]
    return dict(baseline=summarize(a), reuse=summarize(b), **paired(a, b))


def audit(data):
    gate = verify_files(data)
    (control, before), (candidate, after) = [load(data, name, gate) for name in BUILDS]
    if data.resolve() == HERE / "data":
        check_allocations(data, before[15, "cpu_8", 1])
    records = []
    for i, (left, right) in enumerate(zip(control, candidate, strict=True)):
        cell, arm = divmod(i, 4)
        keys = [(cell, ARMS[arm], seed) for seed in range(1, 6)]
        a, b = [[source[key] for key in keys] for source in (before, after)]
        record = {}
        for key in ("population", "length", "prime", "backend", "requests", "submitted",
                    "hit_pct", "batches", "median_best_loss"):
            assert left[key] == right[key]
            record[key] = left[key]
        for name, summary, group in zip(BUILDS, (left, right), (a, b)):
            record.update({name+"_"+k: v for k, v in summary.items() if k not in record})
            record[name+"_mutation_ms"] = summarize(group)["mutation_ms"]
        record.update(paired(a, b))
        record["consistent"] = int(record["wins"] >= 4 and
                                   median(r["elapsed_ns"] for r in b) < median(r["elapsed_ns"] for r in a))
        records.append({k: round(v, 6) if isinstance(v, float) else v for k, v in record.items()})
    return records, before, after


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", nargs="?", type=Path, default=HERE / "data")
    parser.add_argument("--overall", action="store_true")
    args = parser.parse_args()
    records, before, after = audit(args.data.resolve())
    if args.overall:
        keys = sorted(before)
        target = [k for k in keys if before[k]["population"] == 512 and before[k]["length"] == 16]
        assert len(target) == 60
        overall = report(before, after, keys)
        deep = report(before, after, target)
        result = dict(overall=overall, deep_512=deep,
                      consistent=sum(r["consistent"] for r in records),
                      lower_target_peak=deep["peak_rss_saved_mib"] > 0,
                      speed_held=min(overall["speedup"], deep["speedup"]) >= 1)
        print(json.dumps(result, indent=2))
    else:
        writer = csv.DictWriter(sys.stdout, fieldnames=records[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
