"""Interleave Spec 022 and 023 searches on the same seeded arithmetic DAGs.

Run with --verify before --suite, using --bin-dir, --device and --output
for both commands. The first phase exercises all operators and backends.
The second compares six generations at three population sizes, two initial
lengths and three workloads, starting each process with an empty cache.
Write one JSON line per search with total and stage times, peak memory,
actual edits and trace fingerprints. Stop at the first discrepancy.
See hypothesis.md and quickstart.md for interpretation and reproduction.
"""
import argparse
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
WORKLOADS = ("mutation", "crossover", "mixed")
BACKENDS = ("cpu_2", "cpu_8", "sync", "async")
RELEASES = ("022", "023")
CELLS = list(product((32, 128, 512), (6, 16), WORKLOADS))
CHECKS = [(512, 16, w) for w in WORKLOADS]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def schedule(suite):
    job = 0
    for cell, case in enumerate(CELLS if suite else CHECKS):
        for seed in range(6) if suite else (1,):
            for slot in range(4):
                index = (cell + seed + slot) % 4
                for pos in range(2):
                    release = RELEASES[(cell + seed + index + pos) % 2]
                    yield dict(job=job, cell=cell, population=case[0], length=case[1],
                               workload=case[2], seed=seed, backend=BACKENDS[index],
                               build=release, order=slot, build_order=pos, warmup=seed == 0)
                    job += 1


def validate(row, expected, device):
    require(all(row[k] == v for k, v in expected.items()), "Wrong job or order")
    n, w = row["population"], row["workload"]
    t, g, inputs = row["timings"], row["gpu"], row["inputs"]
    counts = t["variation"]
    require((row["generations"], row["samples"], row["batch_limit"]) == (6, 16384, 128),
            "Wrong settings")
    require(row["entries_before"] == row["hits"] == row["failed"] == 0, "Invalid cold run")
    require(row["requests"] == row["submitted"] == inputs["submitted"] >= n and
            n <= row["entries_after"] <= row["requests"] and t["populations"] >= 7,
            "Incomplete search")
    require(0 <= inputs["adapted"] <= row["submitted"] - n and
            inputs["adapted"] <= inputs["changed_nodes"] <= 32 * inputs["adapted"] and
            (inputs["adapted"] == 0) == (inputs["raw"] == inputs["scored"]), "Invalid adaptation")
    require(all(isinstance(x, int) and x >= 0 for x in counts.values()), "Invalid counts")
    changes = [counts[k] for k in ("insertions", "deletions", "edges")]
    require(all((c > 0) == (w != "crossover") for c in changes) and counts["other_mutations"] == 0
            and counts["mutation_attempts"] == sum(changes) + counts["rejected_mutations"]
            + counts["unchanged_mutations"], "Mutation coverage")
    require((counts["accepted_pairs"] > 0) == (w != "mutation") and
            counts["crossover_attempts"] == sum(counts[k] for k in (
                "accepted_pairs", "rejected_pairs", "unchanged_pairs")), "Crossover coverage")
    if w == "mutation":
        require(counts["crossover_attempts"] == 0, "Active crossover in mutation case")
    if w == "crossover":
        require(counts["mutation_attempts"] == 0 and row["submitted"] == n + 2 * counts["accepted_pairs"],
                "Unexpected mutation or crossover work")
    else:
        require(row["submitted"] == n + sum(changes) and row["inherited"] == 0, "Unexpected mutation work")
    require(len(row["trace"]["nodes"]) == len(row["trace"]["best_loss"]) == 8
            and row["trace"]["front"] and t["score_digest"], "Missing trace")
    metal = row["backend"] in ("async", "sync")
    require((g["device"], g["limit"], g["groups"]) == (device, 1048576, 16)
            and g["dispatches"] == (row["batches"] if metal else 0)
            and 0 <= g["peak"] <= g["limit"] and (g["peak"] > 0) == metal, "GPU limits")
    if row["backend"] == "async":
        require(max(0, row["batches"] - t["populations"]) <= g["pairs"] < row["batches"],
                "Invalid two-slot schedule")
    else:
        require(g["pairs"] == g["overlap_ns"] == 0, "Unexpected queue")
    stages = ("evaluation_ns", "offspring_ns", "survival_ns", "archive_ns", "history_ns")
    require(row["elapsed_ns"] == row["init_ns"] + row["other_ns"] + sum(t[k] for k in stages)
            and t["evaluation_ns"] == row["host_ns"] + t["backend_ns"] and
            min(row["init_ns"], t["backend_ns"], *(t[k] for k in stages)) > 0, "Timing mismatch")
    mem = row["memory"]
    require(mem["after"]["peak_rss_bytes"] >= mem["before"]["peak_rss_bytes"] > 0
            and mem["after"]["heap_bytes"] > 0, "Invalid memory")


def signature(row):
    t = row["timings"]
    edits = {k: v for k, v in t["variation"].items() if k != "map_conversions"}
    return (row["trace"], row["inputs"], t["score_digest"], t["populations"], edits,
            row["inherited"], row["entries_after"], row["batches"])


def identity(args):
    binaries = {v: digest(args.bin_dir / v) for v in RELEASES}
    require(len(set(binaries.values())) == 2, "Two different releases required")
    return dict(binaries=binaries, device=args.device, runner=digest(HERE / "run.py"))


def run(args):
    dest = args.output.resolve()
    dest.mkdir(exist_ok=True, parents=True)
    gate = dest / "parity.json"
    initial = identity(args)
    preflight = dest / "preflight.jsonl"
    if args.suite:
        require(json.loads(gate.read_text()) == dict(initial, preflight=digest(preflight)),
                "Preflight did not pass with these inputs")
    path = dest / "matrix.jsonl" if args.suite else preflight
    phase = "suite" if args.suite else "preflight"
    with path.open("x") as stream:
        for job in schedule(args.suite):
            v, backend = job["build"], job["backend"]
            case = [job[k] for k in ("population", "length", "workload", "seed")]
            cmd = [str(args.bin_dir / v), backend, str(args.device), *map(str, case)]
            proc = subprocess.run(cmd, text=True, capture_output=True)
            if proc.returncode:
                stream.write(json.dumps(dict(job, error=proc.stderr, command=cmd)) + "\n")
                raise RuntimeError(f"{job} {proc.stderr}")
            row = json.loads(proc.stdout)
            row.update({k: job[k] for k in ("job", "cell", "build", "order", "build_order", "warmup")})
            stream.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
            stream.flush()
            validate(row, job, args.device)
            if job["job"] % 8 == 0:
                reference = signature(row)
            require(signature(row) == reference, f"Trajectory or work changed at {job}")
            if (job["job"] + 1) % (48 if args.suite else 8) == 0:
                print(phase, job["job"] + 1, "verified", case[:3], flush=True)
    require(identity(args) == initial, "Release or runner changed during execution")
    if args.verify:
        gate.write_text(json.dumps(dict(initial, preflight=digest(preflight)), indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--suite", action="store_true")
    mode.add_argument("--verify", action="store_true")
    parser.add_argument("--device", type=int, required=True)
    parser.add_argument("--bin-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args())
