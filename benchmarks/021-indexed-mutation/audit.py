"""Verify the interleaved streams and write one CSV row per paired setting."""
import argparse
import csv
import gzip
from hashlib import sha256
import io
import json
from math import fsum
from pathlib import Path
import runpy
from statistics import mean, median
import subprocess
import sys
import tempfile

if not __debug__:
    raise SystemExit("Run with assertions enabled")

HERE = Path(__file__).resolve().parent
expected_hash = runpy.run_path(str(HERE.parent / "replay.py"))["expected_hash"]
BASE = HERE.parent / "020-graph-equality"
ORIGINAL = HERE.parent / "019-search-profile"
ARMS = ("cpu_2", "cpu_8", "sync", "async")
BUILDS = ("baseline", "indexed")
MIB = 2**20


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_files(data):
    gate = json.loads((data / "parity.json").read_text())
    for directory in (HERE, BASE, ORIGINAL):
        runner = directory / "run.py"
        assert digest(runner) == expected_hash(runner, gate["runners"][directory.name])
    assert set(gate["binaries"]) == set(BUILDS) and len(set(gate["binaries"].values())) == 2
    if data == HERE / "data":
        env = json.loads((data / "environment.json").read_text())
        assert env["builds"] == gate["binaries"] and env["device"] == gate["device"]
        assert env["baseline_manifest"] == digest(BASE / "data/environment.json")
        assert env["builds"]["baseline"] == json.loads(
            (BASE / "data/parity.json").read_text())["binaries"]["crossover"]
        for file, value in env["sha256"].items():
            assert digest(data / file) == value, file
    return gate


def read_stream(data, build, filename):
    path = data / build / filename
    raw = path.read_bytes() if path.exists() else gzip.decompress(path.with_suffix(".jsonl.gz").read_bytes())
    rows = list(map(json.loads, raw.splitlines()))
    archived = BASE / "data/crossover" / (filename + ".gz")
    hashes = json.loads((BASE / "data/environment.json").read_text())["data_sha256"]
    assert digest(archived) == hashes["crossover/" + archived.name]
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


def paired(a, b):
    old, new = [[r["elapsed_ns"] for r in group] for group in (a, b)]
    ratios = [x/y for x, y in zip(old, new)]
    wins = sum(r > 1 for r in ratios)
    result = dict(pairs=len(a), wins=wins, speedup=median(ratios),
                  median_saved_ms=median(x-y for x, y in zip(old, new))/1e6,
                  median_saved_pct=median(100*(1-1/r) for r in ratios),
                  total_speedup=sum(old)/sum(new))
    for metric in ("peak_rss", "heap"):
        values = [(x["memory"]["after"][metric+"_bytes"] - y["memory"]["after"][metric+"_bytes"])/MIB
                  for x, y in zip(a, b)]
        result[metric+"_saved_mib"] = median(values)
        result[metric+"_wins"] = sum(x > 0 for x in values)
    return result


def summarize(rows):
    elapsed = [r["elapsed_ns"]/1e6 for r in rows]
    peak = [r["memory"]["after"]["peak_rss_bytes"]/MIB for r in rows]
    heap = [r["memory"]["after"]["heap_bytes"]/MIB for r in rows]
    mutation = [sum(r["timings"][key+"_ns"] for key in ("clone", "change", "verify"))/1e6 for r in rows]
    return dict(mean_ms=mean(elapsed), median_ms=median(elapsed), total_s=fsum(elapsed)/1000,
                mean_peak_mib=mean(peak), median_peak_mib=median(peak), max_peak_mib=max(peak),
                mean_heap_mib=mean(heap), median_heap_mib=median(heap), mutation_ms=median(mutation))


def audit(data):
    gate = verify_files(data)
    (control, before), (candidate, after) = [load(data, name, gate) for name in BUILDS]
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
        old, new = [[source[key] for key in sorted(before)] for source in (before, after)]
        print(json.dumps(dict(baseline=summarize(old), indexed=summarize(new),
                              consistent=sum(r["consistent"] for r in records), **paired(old, new)), indent=2))
    else:
        writer = csv.DictWriter(sys.stdout, fieldnames=records[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
