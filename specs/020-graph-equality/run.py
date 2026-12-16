"""Interleave four builds on the original Spec 019 grid.

Run --verify then --suite using the device, executable directory and
output directory in quickstart.md. Each job is a fresh Rust process.
Keep the original backend rotation and rotate build order inside each
job. Require the exact 019 scores, history, front and cache counts
before accepting a record. Output one JSONL stream per build.
"""

import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "specs/019-search-profile"
ORIGINAL = runpy.run_path(str(BASE / "run.py"))
BUILDS = ("baseline", "equality", "mutation", "crossover")
ARMS = ORIGINAL["ARMS"]
require = ORIGINAL["require"]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def identity(args):
    binaries = {name: digest(args.bin_dir / name) for name in BUILDS}
    require(len(set(binaries.values())) == 4, "Expected four distinct binaries")
    return dict(binaries=binaries, device=args.device,
                original_sha256=digest(BASE / "run.py"), runner_sha256=digest(Path(__file__)))


def equivalent(row, ref):
    keys = ("trace", "batches", "hits", "submitted", "inherited", "failed", "requests",
            "entries_before", "entries_after", "generations", "samples", "batch_limit")
    return (all(row[k] == ref[k] for k in keys)
            and row["timings"]["score_digest"] == ref["timings"]["score_digest"]
            and all(row["gpu"][k] == ref["gpu"][k] for k in ("pairs", "groups", "limit", "dispatches")))


def run(args):
    out = args.output.resolve()
    out.mkdir(exist_ok=True, parents=True)
    gate = out / "parity.json"
    initial = identity(args)
    if args.suite:
        require(json.loads(gate.read_text()) == initial, "Verify this build set first")
    cases = ORIGINAL["CELLS" if args.suite else "CHECKS"]
    seeds = range(6) if args.suite else [1]
    filename = "matrix.jsonl" if args.suite else "preflight.jsonl"
    archive = (BASE / "data" / filename).read_text().splitlines()
    require(len(archive) == len(cases)*len(seeds)*len(ARMS), "Incomplete reference")
    with ExitStack() as stack:
        logs = {}
        for name in BUILDS:
            (out / name).mkdir(exist_ok=True)
            logs[name] = stack.enter_context((out / name / filename).open("x"))
        for index, line in enumerate(archive):
            ref = json.loads(line)
            i, position = divmod(index, len(ARMS))
            cell, seed_index = divmod(i, len(seeds))
            seed = seeds[seed_index]
            case = (*cases[cell], seed)
            arm = ARMS[(cell+seed+position) % len(ARMS)]
            ORIGINAL["validate"](ref, case, arm, ref["gpu"]["device"])
            for order in range(len(BUILDS)):
                name = BUILDS[(cell + seed + ARMS.index(arm) + order) % len(BUILDS)]
                cmd = [str(args.bin_dir / name), arm, str(args.device), *map(str, case)]
                proc = subprocess.run(cmd, text=True, capture_output=True)
                if proc.returncode:
                    logs[name].write(json.dumps({"command": cmd, "error": proc.stderr}) + "\n")
                    raise RuntimeError(f"{name} {case} {arm} failed: {proc.stderr}")
                row = json.loads(proc.stdout)
                row.update(cell=cell, order=position, warmup=seed == 0,
                           build=name, build_order=order, job=4*index + order)
                logs[name].write(json.dumps(row, separators=(",", ":")) + "\n")
                logs[name].flush()
                ORIGINAL["validate"](row, case, arm, args.device)
                require(equivalent(row, ref), f"019 mismatch in {name}, {case}, {arm}")
            if (index+1) % (len(ARMS)*len(seeds)) == 0:
                print(f"{cell+1}/{len(cases)} complete {cases[cell]}, {4*(index+1)} searches", flush=True)
    require(identity(args) == initial, "Build changed during execution")
    if args.verify:
        gate.write_text(json.dumps(initial, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--suite", action="store_true")
    parser.add_argument("--device", required=True, type=int)
    parser.add_argument("--bin-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    run(parser.parse_args())
