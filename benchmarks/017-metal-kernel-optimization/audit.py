"""Check the Spec 017 hardware results and calculate throughput for all seven arms."""

import json
import math
import sys
from pathlib import Path
from statistics import mean, median

if not __debug__:
    raise SystemExit("Run with assertions enabled")

directory = Path(__file__).parent / "data"
paths = [directory / "verified.json", directory / "apple-m3-pro.json"]
if len(sys.argv) > 1:
    paths = list(map(Path, sys.argv[1:]))
verified, run = [json.loads(path.read_text()) for path in paths]
assert run["device"] == verified["device"]
assert run["memory_limit"] == verified["memory_limit"] == 2**20
groups = (1, 4, 16, 64)
arms = ("cpu_2", "cpu_8", "metal", *(f"optimized_{n}" for n in groups))
checks = {"metal": verified["full_batch_check"]}
for n in groups:
    variant = verified["optimized"][str(n)]
    checks[f"optimized_{n}"] = variant["batch"]
    stream = variant["stream"]
    stats = stream["stats"]
    assert stream["rows"] == 262147 and stream["graphs"] == 32
    assert stream["late_failure_rejected"] and stats["tiles"] > 1
    assert stats["buffer_reuses"] + 1 == stats["tiles"]
    assert 0 < stats["allocated_bytes"] <= stream["memory_limit"] == 65536
    assert stats["input_bytes"] == 8 * stream["rows"] + 4 * (3 + 32 + 528) * stats["tiles"]
    assert stats["output_bytes"] == 8 * 32 * stats["tiles"]
for document in (verified, run):
    for check in [document["verification"], *document["optimized"].values()]:
        assert check["device_rejected"] and check["isolated_overflow"]
        assert check["history_snapshots_checked_per_run"] == 8
        assert check["restarts"] == [
            {"dispatches": 14, "hits": 0, "submitted": 42},
            {"dispatches": 0, "hits": 42, "submitted": 0},
        ]
for check in checks.values():
    assert check["checked"] == 256 and 0 <= check["max_tolerance_fraction"] <= 1
    assert "memory limit" in check["one_byte_short_rejection"]

b = run["benchmark"]
assert b["workload"] == "arithmetic-dag-v1" and b["precision"] == "f32"
assert (b["graphs"], b["samples"], b["warmups"], b["measured_rounds"]) == (256, 16384, 2, 10)
assert b["release"] and not b["cache"] and len(b["observations"]) == 84
rows = {name: [] for name in arms}
for i, row in enumerate(b["observations"]):
    r, order = divmod(i, len(arms))
    name = arms[(r + order) % len(arms)]
    assert (row["round"], row["order"], row["backend"]) == (r, order, name)
    assert row["warmup"] == (r < 2) and row["successful"] == 256
    assert math.isclose(256e9 / row["elapsed_ns"], row["graphs_per_second"])
    if name in checks:
        m = row["metal"]
        count = 1 if name == "metal" else int(name.split("_")[1])
        assert 0 < m["gpu_ns"] <= m["submit_wait_ns"] <= row["elapsed_ns"]
        assert m["tiles"] == 1 and m["buffer_reuses"] == int(r > 0 and name != "metal")
        assert m["scratch_bytes"] == (0 if count == 1 else 4 * 256 * count)
        assert (m["input_bytes"], m["output_bytes"]) == (138764, 2048)
        assert 140812 + m["scratch_bytes"] <= m["allocated_bytes"] <= run["memory_limit"]
        assert math.isclose(row["max_abs_loss_error"], checks[name]["max_abs_loss_error"])
    else:
        assert row["max_abs_loss_error"] == 0 and "metal" not in row
    if not row["warmup"]:
        rows[name].append(row)

print("backend mean/s median/s wins_vs_cpu2,cpu8,metal wall_us pack alloc upload submit_wait gpu readback")
for name, trials in rows.items():
    times = [t["elapsed_ns"] for t in trials]
    rates = [256e9 / t for t in times]
    summary = b["summary"][name]
    assert len(trials) == 10 and math.isclose(mean(rates), summary["mean_graphs_s"])
    assert math.isclose(median(rates), summary["median_graphs_s"])
    wins = [sum(t < ref["elapsed_ns"] for t, ref in zip(times, rows[other])) for other in arms[:3]]
    stages = ("pack", "allocation", "upload", "submit_wait", "gpu", "readback")
    costs = [median(t["metal"][s + "_ns"] for t in trials) for s in stages] if name in checks else []
    print(name, round(mean(rates)), round(median(rates)), wins,
          *(round(ns / 1000, 2) for ns in [median(times), *costs]))
