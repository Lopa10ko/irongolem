"""Audit the Spec 018 verification and paired timing records using only the standard library."""

import json
import sys
from math import isclose
from pathlib import Path
from statistics import mean, median

if not __debug__:
    raise SystemExit("Run with assertions enabled")

data = Path(__file__).parent / "data"
files = [data / "verified.json", data / "apple-m3-pro.json"]
if len(sys.argv) > 1:
    files = list(map(Path, sys.argv[1:]))
verified, run = [json.loads(p.read_text()) for p in files]
assert verified["device"] == run["device"]
assert verified["memory_limit"] == run["memory_limit"] == 2**20
groups = ("1", "4", "16", "64")
arms = ["cpu_2", "cpu_8"] + [mode + g for g in groups for mode in ("sync_", "async_")]
for doc in (verified, run):
    assert set(doc["verification"]) == set(groups)
    for check in doc["verification"].values():
        assert check["checked"] == 519 and check["exact_sync_match"]
        assert check["queue_checks"] and check["overflow_isolated"] and check["odd_samples"] == 513
        assert check["history_snapshots"] == 8
        assert "memory limit" in check["one_byte_short_rejection"]
        assert check["restarts"] == [
            {"dispatches": 14, "hits": 0, "submitted": 42},
            {"dispatches": 0, "hits": 42, "submitted": 0},
        ]
        assert 0 < check["two_buffers_bytes"] <= run["memory_limit"]

if len(sys.argv) == 1:
    baseline = data.parents[1] / "017-metal-kernel-optimization/data/verified.json"
    control_run = json.loads(baseline.read_text())
    assert control_run["device"] == run["device"]
    for g, control in control_run["optimized"].items():
        assert control["batch"]["checked"] == 256
        assert control["batch"]["max_tolerance_fraction"] <= 1
        assert control["batch"]["allocated_bytes"] * 2 == verified["verification"][g]["two_buffers_bytes"]
        assert control["stream"]["late_failure_rejected"]
        assert control["stream"]["stats"]["allocated_bytes"] <= 65536

b = run["benchmark"]
assert b["workload"] == "arithmetic-dag-v1" and b["precision"] == "f32"
assert b["release"] and not b["cache"]
assert (b["graphs"], b["samples"], b["batches"]) == (256, 16384, 8)
assert (b["warmups"], b["measured_rounds"], len(b["observations"])) == (2, 10, 120)
trials = {arm: [] for arm in arms}
for index, row in enumerate(b["observations"]):
    r, order = divmod(index, len(arms))
    name = arms[(r + order) % len(arms)]
    assert (row["round"], row["order"], row["backend"]) == (r, order, name)
    assert row["warmup"] == (r < 2) and row["successful"] == 2048
    assert row["elapsed_ns"] > 0 and isclose(row["graphs_per_second"], 2048e9 / row["elapsed_ns"])
    mode, g = name.split("_")
    if mode == "cpu":
        assert "metal" not in row and row["max_abs_loss_error"] == 0
    else:
        m = row["metal"]
        slots = 2 if mode == "async" else 1
        check = verified["verification"][g]
        assert m["peak_bytes"] * 2 == slots * check["two_buffers_bytes"]
        assert m["reuses"] == 8 - slots and m["gpu_ns"] > 0
        assert m["input_bytes"] == 8 * 138764 and m["output_bytes"] == 8 * 2048
        assert 0 <= row["max_abs_loss_error"] <= check["max_abs_loss_error"]
        windows = m["windows_ns"]
        assert len(windows) == (8 if slots == 2 else 0)
        overlap = 0
        union = 0
        for i, (start, end, gpu_start, gpu_end, collected) in enumerate(windows):
            assert start < end <= gpu_start < gpu_end <= collected
            union += gpu_end - gpu_start
            if i:
                prior = windows[i-1]
                union -= max(0, min(gpu_end, prior[3]) - max(gpu_start, prior[2]))
                assert prior[1] <= start and end <= prior[4] <= collected
                overlap += max(0, min(end, prior[3]) - max(start, prior[2]))
            if i >= 2:
                assert windows[i-2][4] <= start
        if windows:
            assert 0 < union <= row["elapsed_ns"] + 1000
            assert windows[-1][4] - windows[0][0] <= row["elapsed_ns"] + 1000
            assert abs(sum(w[3] - w[2] for w in windows) - m["gpu_ns"]) <= 16
        else:
            assert m["gpu_ns"] <= row["elapsed_ns"]
        assert overlap == m["overlap_ns"]
    if r >= 2:
        trials[name].append(row)

print("arm mean/s median/s median_ms wins_vs_cpu8 wins_vs_sync overlap_us overlap_pairs peak_bytes")
for name, rows in trials.items():
    assert len(rows) == 10 and sorted(r["order"] for r in rows) == list(range(10))
    times = [r["elapsed_ns"] for r in rows]
    rates = [2048e9 / t for t in times]
    summary = b["summary"][name]
    assert isclose(mean(rates), summary["mean_graphs_s"])
    assert isclose(median(rates), summary["median_graphs_s"])
    wins = sum(t < c["elapsed_ns"] for t, c in zip(times, trials["cpu_8"]))
    comparison = "-"
    if name.startswith("async_"):
        sync = trials[name[1:]]
        assert all(r["max_abs_loss_error"] == c["max_abs_loss_error"] for r, c in zip(rows, sync))
        comparison = sum(t < c["elapsed_ns"] for t, c in zip(times, sync))
    stats = [r["metal"] for r in rows if "metal" in r]
    overlap = median(m["overlap_ns"] for m in stats) / 1000 if stats else 0
    pairs = sum(min(a[3], b[1]) > max(a[2], b[0])
                for m in stats for a, b in zip(m["windows_ns"], m["windows_ns"][1:]))
    print(name, round(mean(rates)), round(median(rates)), round(median(times) / 1e6, 3),
          wins, comparison, round(overlap, 1), pairs, max((m["peak_bytes"] for m in stats), default=0))
