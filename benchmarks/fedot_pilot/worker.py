import argparse
import json
import os
import sys
import time
from pathlib import Path

from evaluator import DeadlineReached, Evaluator, MAX_ATTEMPTS
from frozen_data import digest

MAX_FRAME = 1 << 20


def serve(evaluator, reply, *, parity=False):
    reply({"kind": "ready", "version": 1, "manifest": evaluator.manifest})
    scored_graphs = {}
    next_request = 0
    refitted = False
    while frame := sys.stdin.buffer.readline(MAX_FRAME + 1):
        if len(frame) > MAX_FRAME or not frame.endswith(b"\n"):
            raise ValueError("Invalid request frame size or termination")
        request = json.loads(frame)
        request_id = request["request_id"]
        if type(request_id) is not int or request_id != next_request or refitted:
            raise ValueError("Unexpected request ID or request after final refit")
        next_request += 1
        if request["kind"] == "evaluate":
            started = time.perf_counter()
            individuals = request["individuals"]
            maximum = 1 if evaluator.journal is not None else (
                MAX_ATTEMPTS if parity else (6 if evaluator.branching else MAX_ATTEMPTS)
            )
            if not 0 < len(individuals) <= maximum:
                raise ValueError("Invalid batch size")
            results = []
            for individual in individuals:
                graph = individual["graph"]
                fault = individual.get("row_fault")
                if fault is not None and (not parity or fault not in (
                    "shuffle", "missing", "duplicate", "fit_targets", "score_targets",
                )):
                    raise ValueError("Row fault injection is available only in the parity check")
                result = evaluator.evaluate(
                    individual["id"], graph, capture_graph=request.get("capture_graph", False),
                    row_fault=fault,
                )
                if "fitness" in result:
                    scored_graphs[result["id"]] = graph
                results.append(result)
            reply({
                "kind": "evaluated", "request_id": request_id, "results": results,
                "worker_seconds": time.perf_counter() - started,
            })
        elif request["kind"] == "refit_selected":
            if evaluator.branching:
                raise ValueError("Branching evaluation is development-only")
            individual_id, graph = request["id"], request["graph"]
            if scored_graphs.get(individual_id) != graph:
                raise ValueError("The selected graph must match a scored individual")
            refitted = True
            result = evaluator.evaluate(individual_id, graph, refit=True)
            reply({"kind": "refit_result", "request_id": request_id, **result})
        else:
            raise ValueError(f"Unknown request kind {request['kind']!r}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fedot-root", type=Path, required=True)
    parser.add_argument("--golem-root", type=Path, required=True)
    parser.add_argument("--cache-path", type=Path, required=True)
    parser.add_argument("--split-manifest", type=Path)
    parser.add_argument("--branching", action="store_true")
    parser.add_argument("--dag-parity", action="store_true")
    parser.add_argument("--branching-catalogue", type=Path)
    parser.add_argument("--cv-folds", type=Path)
    parser.add_argument("--distinct-rust-binary", type=Path)
    args = parser.parse_args()
    with os.fdopen(os.dup(sys.stdout.fileno()), "wb") as protocol:
        os.dup2(sys.stderr.fileno(), sys.stdout.fileno())

        def reply(message):
            frame = json.dumps(message, allow_nan=False, separators=(",", ":")).encode() + b"\n"
            if len(frame) > MAX_FRAME:
                raise ValueError("The reply exceeded the frame size limit")
            protocol.write(frame)
            protocol.flush()

        try:
            from timed import Journal, finalist_driver_window

            journal = Journal.from_env("worker")
            if journal is not None and args.dag_parity:
                raise ValueError("Parity must run outside the timed process")
            if args.branching and args.split_manifest is None:
                raise ValueError("Branching evaluation requires a development manifest")
            if journal is not None and args.cv_folds:
                from frozen_data import FrozenSplit

                finalist_driver_window(journal, FrozenSplit(args.split_manifest).manifest, "rust")
            evaluator = Evaluator(args.fedot_root, args.golem_root, args.cache_path, args.split_manifest,
                                  branching=args.branching, cv_path=args.cv_folds, journal=journal)
            if args.distinct_rust_binary:
                from cv_data import read_policy

                policy, policy_digest = read_policy(args.split_manifest.resolve().parents[2])
                observed_digest = digest(args.distinct_rust_binary)
                if (evaluator.manifest.get("policy_sha256") != policy_digest
                        or observed_digest != policy["rust_binary_sha256"]):
                    raise ValueError("Rust executable or suite policy differs from the pin")
                evaluator.manifest["rust_binary_sha256"] = observed_digest
            if args.branching_catalogue:
                evaluator.manifest["catalogue_sha256"] = digest(args.branching_catalogue)
            serve(evaluator, reply, parity=args.dag_parity)
        except DeadlineReached:
            pass
        except Exception as exc:
            reply({"kind": "error", "message": f"{type(exc).__name__}: {exc}"})
            raise
