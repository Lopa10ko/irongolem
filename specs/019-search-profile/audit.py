"""Audit complete searches independently and write a 72-row CSV to stdout."""

import csv
import hashlib
import itertools
import json
from pathlib import Path
from statistics import mean, median
import sys

if not __debug__:
    raise SystemExit("Run with assertions enabled")

ROOT = Path(__file__).parent
DATA = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data"
ARMS = ("cpu_2", "cpu_8", "sync", "async")
CELLS = list(itertools.product((32, 128, 512), (6, 16), (0, 3, 6)))
MIB = 2**20
TOP = ("evaluation", "offspring", "survival", "archive", "history")
DETAIL = ("parent_selection", "crossover", "clone", "change", "verify", "equality")
gate = json.loads((DATA / "parity.json").read_text())
assert gate["runner_sha256"] == hashlib.sha256((ROOT / "run.py").read_bytes()).hexdigest()


def read(name, cases, seeds):
    records = [json.loads(s) for s in (DATA / name).read_text().splitlines()]
    assert len(records) == len(cases) * len(seeds) * len(ARMS)
    work, trace, by_key = {}, {}, {}
    for idx, row in enumerate(records):
        group, pos = divmod(idx, 4)
        cell, seed_idx = divmod(group, len(seeds))
        n, length, prime = cases[cell]
        seed = seeds[seed_idx]
        arm = ARMS[(cell + seed + pos) % 4]
        assert [row[k] for k in ("population", "length", "prime", "seed")] == [n, length, prime, seed]
        assert [row[k] for k in ("cell", "order", "backend", "warmup")] == [cell, pos, arm, seed == 0]
        assert (row["generations"], row["batch_limit"], row["samples"]) == (6, 128, 16384)
        t, g, m = row["timings"], row["gpu"], row["memory"]
        assert row["requests"] == 7*n == row["hits"] + row["submitted"]
        assert row["failed"] == row["inherited"] == 0 and t["populations"] == 7
        assert 0 < row["entries_after"] <= 7*n
        assert 0 <= row["entries_before"] <= row["entries_after"]
        assert row["entries_after"] - row["entries_before"] <= row["submitted"]
        if prime == 0:
            assert row["hits"] == row["entries_before"] == row["prime_ns"] == 0
            assert row["batches"] == 7 * ((n + 127) // 128)
        elif prime == 3:
            assert 4*n <= row["hits"] < 7*n and 0 < row["entries_before"] <= 4*n
            assert row["prime_ns"] > 0
        else:
            assert row["submitted"] == row["batches"] == t["backend_ns"] == 0
            assert row["prime_ns"] > 0
        assert row["batches"] * 128 >= row["submitted"]
        assert (g["limit"], g["device"], g["groups"]) == (MIB, gate["device"], 16)
        assert g["dispatches"] == (row["batches"] if arm in ("async", "sync") else 0)
        assert 0 <= g["peak"] <= MIB and bool(g["peak"]) == bool(g["dispatches"])
        # A prior run includes its initial population as well as its offspring.
        active = {0: 7, 3: 3, 6: 0}[prime]
        assert g["pairs"] == (row["batches"] - active if arm == "async" else 0)
        assert 0 <= g["overlap_ns"] <= t["backend_ns"]
        if not g["pairs"]:
            assert g["overlap_ns"] == 0
        assert all(v >= 0 for k, v in t.items() if k.endswith("_ns"))
        assert row["elapsed_ns"] == row["init_ns"] + row["other_ns"] + sum(t[k+"_ns"] for k in TOP)
        assert row["host_ns"] + t["backend_ns"] == t["evaluation_ns"]
        assert sum(t[k+"_ns"] for k in DETAIL) <= t["offspring_ns"]
        assert all(r["rss_bytes"] > 0 and r["heap_bytes"] > 0 for r in m.values())
        peaks = [m[k]["peak_rss_bytes"] for k in ("initial", "before", "after", "released", "empty")]
        assert peaks == sorted(peaks) and peaks[0] > 0
        tr = row["trace"]
        assert len(tr["nodes"]) == len(tr["best_loss"]) == 8 and tr["front"]
        assert all(n*length <= v <= n*(length+2) for v in tr["nodes"][:7])
        assert all(a >= 0 and length <= b <= length+2 for a, b in tr["front"])
        assert min(a for a, _ in tr["front"]) == tr["best_loss"][-1]
        k = n, length, seed
        expected = t["score_digest"], tr, row["entries_after"]
        assert trace.setdefault(k, expected) == expected
        counts = [row[key] for key in ("requests", "submitted", "hits", "batches", "entries_before")]
        assert work.setdefault((cell, seed), counts) == counts
        by_key[cell, seed, arm] = row
    return by_key


check = read("preflight.jsonl", [(512, 6, 0), (512, 16, 3), (32, 16, 6)], [1])
runs = read("matrix.jsonl", CELLS, range(6))
for j, spec in enumerate([(512, 6, 0), (512, 16, 3), (32, 16, 6)]):
    assert check[j, 1, "async"]["trace"] == runs[CELLS.index(spec), 1, "async"]["trace"]


def summary(i, arm):
    n, length, prime = CELLS[i]
    rows = [runs[i, seed, arm] for seed in range(1, 6)]
    elapsed = [r["elapsed_ns"] / 1e6 for r in rows]
    peak = [r["memory"]["after"]["peak_rss_bytes"] / MIB for r in rows]
    s = dict(population=n, length=length, prime=prime, backend=arm,
             hit_pct=mean(100*r["hits"]/r["requests"] for r in rows),
             requests=sum(r["requests"] for r in rows), submitted=sum(r["submitted"] for r in rows),
             batches=sum(r["batches"] for r in rows), mean_ms=mean(elapsed), median_ms=median(elapsed),
             min_ms=min(elapsed), max_ms=max(elapsed), mean_peak_mib=mean(peak),
             median_peak_mib=median(peak), max_peak_mib=max(peak),
             max_buffer_kib=max(r["gpu"]["peak"] for r in rows)/1024,
             pairs=sum(r["gpu"]["pairs"] for r in rows),
             overlap_ms=median(r["gpu"]["overlap_ns"] for r in rows)/1e6,
             median_best_loss=median(r["trace"]["best_loss"][-1] for r in rows))
    for control in ARMS[:3]:
        times = [runs[i, seed, control]["elapsed_ns"]/1e6 for seed in range(1, 6)]
        s["wins_vs_"+control] = sum(a < b for a, b in zip(elapsed, times))
        s["ratio_vs_"+control] = median(times)/median(elapsed)
    def beats(c):
        return s["wins_vs_"+c] >= 4 and s["ratio_vs_"+c] > 1 and s["submitted"] > 0
    s["gpu_benefit"] = int(arm in ("async", "sync") and beats("cpu_2") and beats("cpu_8"))
    s["async_benefit"] = int(arm == "async" and beats("sync"))
    for stage in TOP + DETAIL + ("backend",):
        s[stage+"_ms"] = median(r["timings"][stage+"_ns"] for r in rows)/1e6
    for stage in ("init", "host", "other", "setup", "prime"):
        s[stage+"_ms"] = median(r[stage+"_ns"] for r in rows)/1e6
    for step in ("initial", "before", "after", "released", "empty"):
        s[step+"_heap_mib"] = median(r["memory"][step]["heap_bytes"] for r in rows)/MIB
    return {k:round(v,5) if isinstance(v,float) else v for k,v in s.items()}


table = [summary(i, arm) for i in range(len(CELLS)) for arm in ARMS]
writer = csv.DictWriter(sys.stdout, fieldnames=table[0], lineterminator="\n")
writer.writeheader()
writer.writerows(table)
