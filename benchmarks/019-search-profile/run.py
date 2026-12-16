"""Run Spec 019 from the workspace root with a release search_profile binary.

Use --verify first, then --suite with the same device and output directory.
Each process runs one complete seeded search, including optional real cache
priming. Record elapsed stages, memory, work and parity in individual JSON
lines. See spec.md and quickstart.md for the fixed controls and budget.
"""

import argparse
import hashlib
import itertools
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
BINARY = ROOT / "target/release/examples/search_profile"
ARMS = ("cpu_2", "cpu_8", "sync", "async")
CELLS = list(itertools.product((32, 128, 512), (6, 16), (0, 3, 6)))
CHECKS = [(512, 6, 0), (512, 16, 3), (32, 16, 6)]


def require(cond, message):
    if not cond:
        raise ValueError(message)


def validate(r, case, arm, device):
    n, length, prime, seed = case
    require((r["population"], r["length"], r["prime"], r["seed"]) == case, "Wrong case")
    require(r["backend"] == arm and r["gpu"]["device"] == device, "Wrong device or backend")
    t, g = r["timings"], r["gpu"]
    require(r["requests"] == 7*n == r["submitted"] + r["hits"], "Wrong work budget")
    require(r["failed"] == r["inherited"] == 0 and t["populations"] == 7, "Search incomplete")
    require(len(r["trace"]["nodes"]) == 8 and r["trace"]["front"], "History incomplete")
    require(0 < r["entries_after"] <= 7*n, "Invalid cache size")
    if prime == 0:
        require(r["hits"] == r["entries_before"] == 0, "Cold cache hit")
    elif prime == 3:
        require(4*n <= r["hits"] < 7*n, "Invalid partial cache")
    else:
        require(r["hits"] == 7*n and r["batches"] == 0, "Warm cache miss")
    metal = arm in ("async", "sync")
    require(g["dispatches"] == (r["batches"] if metal else 0), "Wrong dispatch count")
    require(0 <= g["peak"] <= 1048576 and (g["peak"] > 0) == (g["dispatches"] > 0), "Memory limit")
    require(r["memory"]["after"]["peak_rss_bytes"] > 0, "Missing memory measurement")
    if arm == "async" and n == 512 and prime == 0:
        require(g["pairs"] == 21, "Two-slot scheduling failed")


def run(args):
    out = args.output.resolve()
    out.mkdir(exist_ok=True, parents=True)
    identity = {"binary_sha256": hashlib.sha256(BINARY.read_bytes()).hexdigest(),
                "device": args.device, "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    gate = out / "parity.json"
    if args.suite:
        require(json.loads(gate.read_text()) == identity, "Run --verify with this build first")
    cases = CELLS if args.suite else CHECKS
    seeds = range(6) if args.suite else [1]
    path = out / ("matrix.jsonl" if args.suite else "preflight.jsonl")
    traces = {}
    with path.open("x") as log:
        for i, cell in enumerate(cases):
            for seed in seeds:
                case = (*cell, seed)
                matched = None
                for pos in range(len(ARMS)):
                    arm = ARMS[(i+seed+pos) % len(ARMS)]
                    command = [str(BINARY), arm, str(args.device), *map(str, case)]
                    p = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
                    if p.returncode:
                        log.write(json.dumps({"case": case, "backend": arm, "error": p.stderr}) + "\n")
                        raise RuntimeError(f"{case} {arm} failed: {p.stderr}")
                    r = json.loads(p.stdout)
                    r.update(order=pos, cell=i, warmup=args.suite and seed == 0)
                    log.write(json.dumps(r, separators=(",", ":")) + "\n")
                    log.flush()
                    validate(r, case, arm, args.device)
                    key = (cell[0], cell[1], seed)
                    trace = (r["trace"], r["timings"]["score_digest"])
                    require(traces.setdefault(key, trace) == trace, f"Trajectory changed: {case} {arm}")
                    work = [r[k] for k in ("batches", "hits", "submitted", "entries_before", "entries_after")]
                    require(matched is None or matched == work, f"Work changed: {case} {arm}")
                    matched = work
            print(f"{i+1}/{len(cases)} complete {cell}", flush=True)
    require(hashlib.sha256(BINARY.read_bytes()).hexdigest() == identity["binary_sha256"], "Build changed")
    if args.verify:
        gate.write_text(json.dumps(identity, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--suite", action="store_true")
    parser.add_argument("--device", required=True, type=int)
    parser.add_argument("--output", required=True, type=Path)
    run(parser.parse_args())
