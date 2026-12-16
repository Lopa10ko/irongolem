"""Audit raw 023 observations and reproduce per-setting CSV or --overall JSON."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
from hashlib import sha256
from itertools import product
import json
import math
from pathlib import Path
import runpy
from statistics import mean, median
import sys

from run import BACKENDS, HERE, RELEASES, WORKLOADS, digest, require, validate

expected_hash = runpy.run_path(str(HERE.parent / "replay.py"))["expected_hash"]
DATA = HERE / "data"
MIB = 1024 ** 2


def observations(directory):
    archived = directory.resolve() == DATA
    gate = json.loads((directory / "parity.json").read_text())
    require(gate["runner"] == digest(HERE / "run.py"), "Runner changed")
    require(set(gate["binaries"]) == set(RELEASES) and len(set(gate["binaries"].values())) == 2,
            "Incorrect releases")
    if archived:
        meta = json.loads((DATA / "environment.json").read_text())
        require(meta["builds"] == gate["binaries"] and meta["device"] == gate["device"], "Wrong release or device")
        for group, root in (("sha256", DATA), ("harness", HERE)):
            for name, value in meta[group].items():
                if group == "harness":
                    value = expected_hash(root / name, value)
                require(digest(root / name) == value, f"Hash mismatch in {name}")
        require(meta["baseline_manifest"] == digest(HERE.parent / "022-allocation-reuse/data/environment.json"),
                "Baseline manifest mismatch")
    for phase in ("preflight", "matrix"):
        source = directory / (phase + ".jsonl")
        raw = gzip.decompress(source.with_suffix(".jsonl.gz").read_bytes()) if archived else source.read_bytes()
        if phase == "preflight":
            require(sha256(raw).hexdigest() == gate["preflight"], "Invalid preflight certificate")
        yield [json.loads(line) for line in raw.splitlines()]


def check(preflight, matrix, device):
    require((len(preflight), len(matrix)) == (24, 864), "Missing or extra jobs")
    comparisons = defaultdict(dict)
    traces, conversions = {}, {}
    first = Counter()
    for warm_check, rows in ((True, preflight), (False, matrix)):
        settings = list(product((512,) if warm_check else (32, 128, 512),
                                (16,) if warm_check else (6, 16), WORKLOADS))
        for index, row in enumerate(rows):
            cell, sub = divmod(index, 8 if warm_check else 48)
            n, length, workload = settings[cell]
            seed, sub = divmod(sub, 8)
            seed = 1 if warm_check else seed
            order, build_order = divmod(sub, 2)
            backend = BACKENDS[(cell + seed + order) % 4]
            release = RELEASES[(order + build_order) % 2]
            expected = dict(job=index, cell=cell, population=n, length=length, workload=workload,
                            seed=seed, build=release, backend=backend, order=order,
                            build_order=build_order, warmup=seed == 0)
            validate(row, expected, device)
            t = row["timings"]
            require(row["submitted"] <= 128 * row["batches"] and row["inherited"] >= 0,
                    "Invalid batches")
            require(all(math.isfinite(x) and x >= 0 for x in row["trace"]["best_loss"]) and
                    all(math.isfinite(loss) and 1 <= size <= 32 for loss, size in row["trace"]["front"]),
                    "Invalid scores")
            require(0 < row["memory"]["after"]["rss_bytes"] and row["elapsed_ns"] > 0,
                    "Missing time or RSS")
            key = (n, length, workload, seed)
            edits = t["variation"].copy()
            maps = edits.pop("map_conversions")
            require(conversions.setdefault((*key, release), maps) == maps, "Inconsistent conversions")
            signature = [row[k] for k in ("inputs", "trace", "batches", "requests", "submitted",
                                         "failed", "hits", "inherited", "entries_after")]
            signature.extend((t["score_digest"], t["populations"], edits))
            require(traces.setdefault(key, signature) == signature, f"Parity mismatch at {key}")
            if not warm_check and seed:
                pair = comparisons[(*key, backend)]
                require(release not in pair, "Duplicate build")
                pair[release] = row
                if build_order == 0:
                    first[release] += 1
    require(len(traces) == 108 and len(comparisons) == 360 and
            all(first[v] == 180 for v in RELEASES), "Wrong coverage or pairing")
    pairs = [(r["022"], r["023"]) for r in comparisons.values()]
    return pairs


def summary(pairs):
    old, new = zip(*pairs)
    result = dict(pairs=len(pairs))
    for label, rows in zip(RELEASES, (old, new)):
        for metric, series in [
            ("ms", [r["elapsed_ns"] / 1e6 for r in rows]),
            ("peak_mib", [r["memory"]["after"]["peak_rss_bytes"] / MIB for r in rows]),
            ("heap_mib", [r["memory"]["after"]["heap_bytes"] / MIB for r in rows]),
            ("offspring_ms", [r["timings"]["offspring_ns"] / 1e6 for r in rows]),
        ]:
            result[f"{label}_mean_{metric}"] = mean(series)
            result[f"{label}_median_{metric}"] = median(series)
        result[f"{label}_map_conversions"] = sum(r["timings"]["variation"]["map_conversions"] for r in rows)
    times = [a["elapsed_ns"] / b["elapsed_ns"] for a, b in pairs]
    saved = [(a["memory"]["after"]["peak_rss_bytes"] - b["memory"]["after"]["peak_rss_bytes"]) / MIB
             for a, b in pairs]
    result.update(median_speedup=median(times), median_time_saved_pct=median(100 * (1-1/x) for x in times),
                  faster=sum(x > 1 for x in times), median_peak_saved_mib=median(saved),
                  mean_peak_saved_mib=mean(saved), lower_peak=sum(x > 0 for x in saved),
                  equal_peak=sum(x == 0 for x in saved), higher_peak=sum(x < 0 for x in saved))
    for key in ("submitted", "inherited", "entries_after"):
        result[key] = sum(r[key] for r in old)
    result["adapted"] = sum(r["inputs"]["adapted"] for r in old)
    for k in ("insertions", "deletions", "edges", "accepted_pairs", "mutation_attempts", "crossover_attempts"):
        result[k] = sum(r["timings"]["variation"][k] for r in old)
    return {k: round(v, 6) if isinstance(v, float) else v for k, v in result.items()}


def groups(pairs):
    settings = defaultdict(list)
    for old, new in pairs:
        key = tuple(old[k] for k in ("workload", "population", "length", "backend"))
        settings[key].append((old, new))
    require(len(settings) == 72 and all(len(group) == 5 for group in settings.values()),
            "Expected five paired seeds per setting")
    for (w, n, length, backend), group in settings.items():
        yield dict(workload=w, population=n, length=length, backend=backend, **summary(group))


def report(pairs):
    def split(deep):
        return {w: summary([(a,b) for a,b in pairs if a["workload"] == w and
                            (not deep or (a["population"],a["length"]) == (512,16))])
                for w in WORKLOADS}
    return dict(all=summary(pairs), workloads=split(False), large_deep=split(True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=DATA)
    parser.add_argument("--overall", action="store_true")
    args = parser.parse_args()
    gate = json.loads((args.directory / "parity.json").read_text())
    pairs = check(*observations(args.directory), gate["device"])
    rows = list(groups(pairs))
    if args.overall:
        print(json.dumps(report(pairs), indent=2))
    else:
        writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
