"""Interleave Spec 021 and allocation reuse on the fixed 019 search matrix."""
import argparse
from contextlib import ExitStack
import gzip
import json
from pathlib import Path
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "021-indexed-mutation"
PRIOR = runpy.run_path(str(BASE / "run.py"))
PREVIOUS = PRIOR["PREVIOUS"]
ORIGINAL = PREVIOUS["ORIGINAL"]
require = PREVIOUS["require"]
digest = PREVIOUS["digest"]
ARMS = ORIGINAL["ARMS"]
BUILDS = ("baseline", "reuse")


def identity(args):
    binaries = {name: digest(args.bin_dir / name) for name in BUILDS}
    require(len(set(binaries.values())) == 2, "Expected two different releases")
    runners = [HERE / "run.py", BASE / "run.py", PRIOR["BASE"] / "run.py", PREVIOUS["BASE"] / "run.py"]
    return dict(binaries=binaries, device=args.device,
                runners={p.parent.name: digest(p) for p in runners})


def run(args):
    out = args.output.resolve()
    out.mkdir(exist_ok=True, parents=True)
    gate = out / "parity.json"
    initial = identity(args)
    if args.suite:
        require(json.loads(gate.read_text()) == initial, "Verify both releases first")
    cases = ORIGINAL["CELLS" if args.suite else "CHECKS"]
    seeds = range(6) if args.suite else [1]
    filename = "matrix.jsonl" if args.suite else "preflight.jsonl"
    archive = BASE / "data/indexed" / (filename + ".gz")
    hashes = json.loads((BASE / "data/environment.json").read_text())["sha256"]
    require(digest(archive) == hashes["indexed/" + archive.name], "021 archive mismatch")
    with gzip.open(archive, "rt") as source:
        refs = list(map(json.loads, source))
    require(len(refs) == len(cases)*len(seeds)*len(ARMS), "Incomplete reference")
    with ExitStack() as stack:
        logs = {}
        for name in BUILDS:
            (out / name).mkdir(exist_ok=True)
            logs[name] = stack.enter_context((out / name / filename).open("x"))
        for index, ref in enumerate(refs):
            group, slot = divmod(index, len(ARMS))
            cell, seed_index = divmod(group, len(seeds))
            seed = seeds[seed_index]
            case = (*cases[cell], seed)
            arm = ARMS[(cell + seed + slot) % len(ARMS)]
            ORIGINAL["validate"](ref, case, arm, ref["gpu"]["device"])
            for position in range(2):
                name = BUILDS[(cell + seed + ARMS.index(arm) + position) % 2]
                cmd = [str(args.bin_dir / name), arm, str(args.device), *map(str, case)]
                proc = subprocess.run(cmd, text=True, capture_output=True)
                if proc.returncode:
                    logs[name].write(json.dumps({"command": cmd, "error": proc.stderr}) + "\n")
                    raise RuntimeError(f"{name} {case} {arm} failed: {proc.stderr}")
                row = json.loads(proc.stdout)
                row.update(cell=cell, order=slot, warmup=seed == 0,
                           build=name, build_order=position, job=2*index + position)
                logs[name].write(json.dumps(row, separators=(",", ":")) + "\n")
                logs[name].flush()
                ORIGINAL["validate"](row, case, arm, args.device)
                require(PREVIOUS["equivalent"](row, ref), f"021 mismatch in {name}, {case}, {arm}")
            if (index+1) % (len(ARMS)*len(seeds)) == 0:
                print(f"{cell+1}/{len(cases)} complete {cases[cell]}, {2*(index+1)} searches", flush=True)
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
