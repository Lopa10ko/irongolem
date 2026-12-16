import argparse
import fcntl
import hashlib
import json
import math
import os
import platform
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

NANOSECOND = 1_000_000_000
TERM_GRACE_NS = 250_000_000
CHECKPOINTS = (15, 30, 45, 60)
JOURNAL_NAMES = ("driver", "worker")


def clock_ns():
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def read_json(file_path):
    return json.loads(file_path.read_bytes())


def write_json(file_path, value):
    with file_path.open("x") as output:
        json.dump(value, output, sort_keys=True, indent=2, allow_nan=False)
        output.write("\n")


class Journal:
    def __init__(self, path, origin_ns, deadline_ns, *, clock=clock_ns):
        self.path = path
        self.origin_ns = origin_ns
        self.deadline_ns = deadline_ns
        self.clock = clock
        self.sequence = 0
        self.output = path.open("xb", buffering=0)

    @classmethod
    def from_env(cls, name):
        directory = os.environ.get("IRONGOLEM_TIMED_DIR")
        if directory is None:
            return None
        origin = int(os.environ["IRONGOLEM_ORIGIN_NS"])
        deadline = int(os.environ["IRONGOLEM_DEADLINE_NS"])
        require(0 < origin < deadline, "Invalid timed clock window")
        return cls(Path(directory) / f"{name}.jsonl", origin, deadline)

    def before_deadline(self):
        return self.clock() < self.deadline_ns

    def emit(self, kind, *, only_before_deadline=False, **fields):
        if kind == "outcome":
            self.emit("payload", id=fields["id"], result=fields.pop("result"))
            fields["payload_seq"] = self.sequence - 1
        timestamp = self.clock()
        if only_before_deadline and timestamp >= self.deadline_ns:
            return None
        record = {"seq": self.sequence, "kind": kind, "at_ns": timestamp, **fields}
        frame = memoryview(json.dumps(record, separators=(",", ":"), allow_nan=False).encode() + b"\n")
        while frame:
            frame = frame[self.output.write(frame):]
        self.sequence += 1
        return timestamp

    def close(self):
        self.output.close()


def fixture_entry():
    journal = Journal.from_env("driver")
    require(journal is not None, "The process fixture requires the supervisor")
    journal.emit("fixture", phase="ready")
    time.sleep(120)


def read_events(path):
    if not path.exists():
        return [], None, False
    payload = path.read_bytes()
    lines = payload.split(b"\n")
    torn = bool(lines.pop())
    events = []
    for line in lines:
        record = json.loads(line)
        require(isinstance(record, dict) and type(record.get("seq")) is int
                and record["seq"] == len(events) and type(record.get("at_ns")) is int
                and (not events or events[-1]["at_ns"] <= record["at_ns"])
                and isinstance(record.get("kind"), str), f"Invalid journal sequence or clock at {path}")
        events.append(record)
    return events, sha(payload), torn


def checkpoint(rows, limit):
    eligible = [row for row in rows if row["completed_ns"] <= limit and "fitness" in row]
    return {
        "completed": len(eligible),
        "distinct_graphs": len({row["graph_id"] for row in eligible}),
        "distinct_predictions": len({tuple(label for fold in row["folds"] for label in fold["labels"])
                                     for row in eligible}),
        "best_f1": max((-row["fitness"] for row in eligible), default=None),
    }


def replay(driver_events, worker_events, catalogue, driver, origin, deadline, *, cache_sources=None):
    admissions, completions, fold_starts, fold_ends = {}, {}, {}, {}
    admitted_graphs, outcomes, late_admissions = set(), set(), set()
    payloads = {}
    manifest, ready_ns, stop, interruption = None, None, None, None
    reuse, late, violations = 0, 0, []
    driver_times = {}
    cached_individuals = set()
    for sequence, row in enumerate(driver_events):
        kind, at = row["kind"], row["at_ns"]
        require(at >= origin, "Driver journal predates launch")
        if kind == "ready":
            require(ready_ns is None and not admissions and isinstance(row["manifest"], dict),
                    "Invalid driver readiness event")
            manifest, ready_ns = row["manifest"], at
        elif kind == "admit":
            require(ready_ns is not None and stop is None, "Dispatch outside a ready run")
            if at >= deadline:
                violations.append("individual admitted at or after cutoff")
                late_admissions.add(row["id"])
                continue
            key, gid, parent, cls, generation = (row[k] for k in ("id", "graph_id", "parent_id", "edit", "generation"))
            require(type(key) is int and key >= 0 and (not admissions or key > next(reversed(admissions)))
                    and gid in catalogue["graphs"] and type(generation) is int and generation >= 0,
                    "Invalid individual identity or graph")
            if key < len(catalogue["starters"]):
                require(gid == catalogue["starters"][key] and parent is None and cls is None and generation == 0,
                        "Invalid timed starter")
            else:
                require(type(parent) is int and parent in completions and "fitness" in completions[parent]
                        and gid in catalogue["neighbors"][admissions[parent]["graph_id"]].get(cls, ())
                        and (driver != "rust" or admissions[parent]["generation"] < generation),
                        "Invalid timed mutation lineage")
            if driver == "rust":
                require(gid not in admitted_graphs,
                        "Rust timed policy repeated a graph ID")
            admitted_graphs.add(gid)
            admissions[key] = {**row, "graph": catalogue["graphs"][gid]}
        elif kind == "payload":
            key = row["id"]
            require(key in admissions or key in late_admissions, "Outcome payload lacks an admitted individual")
            payloads[sequence] = row
        elif kind == "outcome":
            key, payload_sequence = row["id"], row["payload_seq"]
            require(type(payload_sequence) is int and payload_sequence == sequence - 1
                    and payload_sequence in payloads, "Invalid outcome payload reference")
            payload = payloads[payload_sequence]
            require(payload["id"] == key and payload["at_ns"] <= at, "Outcome disagrees with the staged payload")
            result = payload["result"]
            hit = result.get("cache_source")
            if hit is not None:
                cached_individuals.add(key)
            if key in late_admissions:
                late += 1
                continue
            require(key in admissions and key not in outcomes and result.get("id") == key
                    and at >= admissions[key]["at_ns"] and stop is None, "Invalid timed result identity")
            outcomes.add(key)
            if at > deadline:
                late += 1
                continue
            folds = result.get("folds")
            require(isinstance(folds, list) and len(folds) == 5
                    and [slot.get("fold") for slot in folds] == list(range(5))
                    and ("fitness" in result) != ("error" in result), "Invalid timed CV outcome")
            if "fitness" in result:
                fitness = result["fitness"]
                require(type(fitness) in (int, float) and math.isfinite(fitness) and -1 <= fitness <= 0
                        and all(slot.get("status") == "scored" and slot.get("root_fit_invoked") is (hit is None)
                                and isinstance(slot.get("labels"), list) for slot in folds),
                        "Invalid timed fitness")
            entry = admissions[key]
            if hit is not None:
                verify_cache_hit(result, entry["graph_id"], cache_sources)
                require(row["worker_seconds"] == 0, "A cached evaluation reported worker time")
            completions[key] = {**result, **{field: entry[field] for field in
                                           ("id", "graph_id", "graph", "parent_id", "edit", "generation")},
                                "admitted_ns": entry["at_ns"], "completed_ns": at,
                                **{field: row[field] for field in ("worker_seconds", "round_trip_seconds")
                                   if field in row},
                                "payload_sha256": sha(json.dumps(result, sort_keys=True, separators=(",", ":"),
                                                                 allow_nan=False).encode())}
        elif kind == "reuse":
            count = row["count"]
            require(type(count) is int and count >= 0, "Invalid reuse count")
            if at <= deadline:
                reuse += count
        elif kind == "end":
            require(stop is None and isinstance(row["reason"], str), "Duplicate or invalid run end")
            stop = row["reason"]
            interruption = row.get("interruption", row.get("error"))
            driver_times = row.get("timings", {})
        else:
            raise ValueError(f"Unknown driver journal event {kind}")
    for row in worker_events:
        kind, at = row["kind"], row["at_ns"]
        require(at >= origin and kind in ("fold_start", "fold_end"), "Invalid worker journal event")
        key = (row["id"], row["fold"])
        require(key[0] not in cached_individuals, "A cached evaluation dispatched physical work")
        if key[0] in late_admissions:
            continue
        require(key[0] in admissions and type(key[1]) is int and 0 <= key[1] < 5
                and at >= admissions[key[0]]["at_ns"], "Fold lacks a matching admitted individual")
        if kind == "fold_start":
            require(key not in fold_starts, "Fold work started twice")
            if at >= deadline:
                violations.append("fold admitted at or after cutoff")
                continue
            fold_starts[key] = at
        else:
            require(key in fold_starts and key not in fold_ends and at >= fold_starts[key]
                    and type(row["root_fit_invoked"]) is bool and type(row["node_fits"]) is int
                    and row["node_fits"] >= 0, "Fold confirmation has no matching entry")
            if at <= deadline:
                fold_ends[key] = row
    root_calls, node_fits = {}, {}
    for key, row in fold_ends.items():
        root_calls[key], node_fits[key] = row["root_fit_invoked"], row["node_fits"]
    for individual, row in completions.items():
        for slot in row["folds"]:
            key = (individual, slot["fold"])
            invoked = slot.get("root_fit_invoked")
            if invoked is not None:
                if cache_sources is not None and invoked and "fitness" in row:
                    require(key in root_calls and node_fits[key] == slot["node_fits"],
                            "A fresh scored fold needs matching physical work")
                require(root_calls.get(key, invoked) == invoked, "Fold outcomes disagree about root work")
                root_calls[key] = invoked
                node_fits[key] = slot.get("node_fits", 0)
    evaluated = [completions[key] for key in admissions if key in completions]
    successful = [row for row in evaluated if "fitness" in row]
    cache_counts = ({} if cache_sources is None else {
        "cache_hits": sum("cache_source" in row for row in successful),
        "fresh_successful": sum("cache_source" not in row for row in successful),
    })
    winner = min(successful, key=lambda row: (row["fitness"], row["id"])) if successful else None
    return {
        "manifest": manifest, "ready_ns": ready_ns, "reported_stop": stop, "timings": driver_times,
        "interruption": interruption,
        "evaluations": evaluated,
        "counts": {
            "attempted": len(admissions), "successful": len(successful), "reused": reuse,
            "distinct_graphs": len({row["graph_id"] for row in successful}),
            "failed": len(completions) - len(successful), "incomplete": len(admissions) - len(completions),
            "late": late, "root_fit_invocations": sum(root_calls.values()),
            "unknown_root_fits": len(fold_starts.keys() - root_calls.keys()),
            "node_fits": sum(node_fits.values()), **cache_counts,
        },
        "winner": ({key: winner[key] for key in ("id", "graph_id", "graph", "fitness")} if winner else None),
        "violations": violations,
    }


def verify_cache_hit(result, graph_id, sources):
    source = result["cache_source"]
    require(sources is not None and type(source) is dict
            and set(source) == {"restart", "id", "payload_sha256"}
            and type(source["restart"]) is int and type(source["id"]) is int,
            "Invalid cache provenance")
    observed = sources.get((source["restart"], source["id"]))
    physical = ("node_fits", "fit_seconds", "score_seconds", "evaluation_other_seconds")
    scored = ("fold", "status", "fit_rows_sha256", "score_rows_sha256", "fitness", "labels")
    require(observed is not None and observed["graph_id"] == graph_id
            and observed["payload_sha256"] == source["payload_sha256"]
            and observed["fitness"] == result["fitness"]
            and result["charged_slots"] == 0
            and all(result.get(field, 0) == 0 for field in physical)
            and len(observed["folds"]) == len(result["folds"])
            and all(
                all(hit[key] == fresh[key] for key in scored)
                and all(hit[field] == 0 for field in (*physical, "node_predictions"))
                and all(hit[key] is False for key in ("fit_started", "fit_completed", "root_fit_invoked"))
                for hit, fresh in zip(result["folds"], observed["folds"], strict=True)
            ), "Cached result differs from the earlier fresh evaluation or represents physical work")


def read_cache_sources(inputs):
    sources = {}
    window, workload = inputs["window"], inputs["manifest"]
    keys = ("dataset_id", "frozen_split_sha256", "folds_sha256", "policy_sha256",
            "rust_binary_sha256", "catalogue_sha256", "fit_seed")
    seen = set()
    for ref in inputs["cache_sources"]:
        restart = ref["restart"]
        expected = finalist_window(window["dataset"], "cached", window["trial"], restart)
        path = Path(ref["path"])
        payload = path.read_bytes()
        require(window["arm"] == "cached" and restart < window["restart"] and restart not in seen
                and sha(payload) == ref["sha256"], "Invalid predecessor receipt")
        seen.add(restart)
        run = json.loads(payload)
        prior = run["manifest"]
        require(run["implementation"] == "rust" and run["timed"]["valid"] and run["timed"]["ready"]
                and prior["window"] == expected
                and all(prior[key] == workload[key] for key in keys),
                "Cache predecessor crosses a workload or window boundary")
        origin, cutoff = (run["timed"][field] for field in ("origin_ns", "deadline_ns"))
        for row in run["evaluations"]:
            if ("fitness" in row and "cache_source" not in row
                    and origin <= row["admitted_ns"] <= row["completed_ns"] <= cutoff):
                sources[restart, row["id"]] = row
    return sources


def group_alive(group):
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        # Darwin can report EPERM while the group leader is exiting.
        return True
    return True


def send_group(group, signum):
    try:
        os.killpg(group, signum)
    except (ProcessLookupError, PermissionError):
        return None
    return clock_ns()


def finish_group(process, trigger, tolerance):
    deadline = trigger + tolerance
    group = process.pid
    process.poll()
    term = send_group(group, signal.SIGTERM) if group_alive(group) else None
    kill = None
    while True:
        process.poll()
        if not group_alive(group):
            return term, kill, True
        now = clock_ns()
        if kill is None and now >= trigger + TERM_GRACE_NS:
            kill = send_group(group, signal.SIGKILL)
        if now >= deadline:
            break
        time.sleep(min(0.005, (deadline - now) / NANOSECOND))
    process.poll()
    gone = not group_alive(group)
    return term, kill, gone


def supervise(command, journal_dir, budget, tolerance):
    require(budget > 0 and tolerance > TERM_GRACE_NS, "Invalid supervisor budget")
    environment = dict(os.environ, IRONGOLEM_TIMED_DIR=str(journal_dir.resolve()))
    process = None
    with tempfile.TemporaryDirectory(prefix="irongolem-timed-cache-") as cache, (
        journal_dir / "stdout.log"
    ).open("xb") as stdout, (journal_dir / "stderr.log").open("xb") as stderr:
        environment["IRONGOLEM_TIMED_CACHE"] = cache
        start = clock_ns()
        deadline = start + budget
        environment.update(IRONGOLEM_ORIGIN_NS=str(start), IRONGOLEM_DEADLINE_NS=str(deadline))
        launch_error = None
        try:
            process = subprocess.Popen(command, env=environment, stdout=stdout, stderr=stderr,
                                       start_new_session=True, stdin=subprocess.DEVNULL)
            while process.poll() is None and (left := deadline - clock_ns()) > 0:
                time.sleep(min(0.005, left / NANOSECOND))
            detected = clock_ns()
            hit_deadline = detected >= deadline
            trigger = deadline if hit_deadline else detected
            reason = "deadline" if hit_deadline else "driver_exit"
        except OSError as exc:
            launch_error = str(exc)
            trigger = clock_ns()
            reason = "launch_error"
        except BaseException:
            if process is not None:
                finish_group(process, clock_ns(), tolerance)
            raise
        term, kill, gone = finish_group(process, trigger, tolerance) if process is not None else (None, None, True)
        finished = clock_ns()
        evidence = {
            "origin_ns": start, "deadline_ns": deadline, "trigger_ns": trigger,
            "term_ns": term, "kill_ns": kill, "finished_ns": finished, "group_gone": gone,
            "cleanup_ns": max(0, finished - trigger), "reason": reason,
            "returncode": process.returncode if process is not None else None, "launch_error": launch_error,
        }
    write_json(journal_dir / "supervisor.json", evidence)
    return evidence


def journal_path(suite, dataset, driver, seed):
    return suite / dataset / "journals" / f"{driver}-{seed}"


def pin_host(suite):
    observed = {"platform": platform.platform(), "logical_cpus": os.cpu_count()}
    if sys.platform == "darwin":
        report = json.loads(subprocess.check_output(["/usr/sbin/system_profiler", "SPHardwareDataType", "-json"]))
        hardware = report["SPHardwareDataType"][0]
        for key in ("chip_type", "number_processors", "physical_memory", "machine_model"):
            observed[key] = hardware[key]
    host = suite / "host.json"
    if not host.exists():
        write_json(host, observed)
    require(read_json(host) == observed, "Timed hardware differs from the suite host pin")
    return sha(host.read_bytes())


def terminal_record(journal_dir, pin, catalogue):
    control = read_json(journal_dir / "supervisor.json")
    fallback = read_json(journal_dir / "run-inputs.json")
    origin, deadline = control["origin_ns"], control["deadline_ns"]
    require(deadline - origin == pin["time_budget_ns"], "Timed budget changed")
    driver = fallback["implementation"]
    records, digests, torn, invalid = {}, {}, [], []
    for name in JOURNAL_NAMES:
        source = journal_dir / f"{name}.jsonl"
        try:
            records[name], digests[name], partial = read_events(source)
            if partial:
                torn.append(name)
        except ValueError as error:
            records[name], digests[name] = [], sha(source.read_bytes())
            invalid.append(f"{name} journal: {error}")
    if any(event["at_ns"] > control["finished_ns"] for events in records.values() for event in events):
        invalid.append("a process event postdates group cleanup")
    cache_sources = None
    try:
        if "cache_sources" in fallback:
            cache_sources = read_cache_sources(fallback)
        result = replay(records["driver"], records["worker"], catalogue, driver, origin, deadline,
                        cache_sources=cache_sources)
        manifest = result["manifest"] if result["manifest"] is not None else fallback["manifest"]
        require(all(manifest.get(k) == v for k, v in fallback["manifest"].items()),
                "Driver manifest differs from suite pins")
    except (ValueError, KeyError, TypeError, OSError) as error:
        invalid.append(f"Journal replay: {error}")
        result = replay([], [], catalogue, driver, origin, deadline,
                        cache_sources={} if "cache_sources" in fallback else None)
        manifest = fallback["manifest"]
    ready_ns = result["ready_ns"]
    require(origin <= control["trigger_ns"] <= control["finished_ns"]
            and control["cleanup_ns"] == control["finished_ns"] - control["trigger_ns"]
            and (control["reason"] != "deadline" or control["trigger_ns"] == deadline), "Invalid supervisor timing")
    violations = invalid + result["violations"]
    if not control["group_gone"] or control["cleanup_ns"] > pin["shutdown_tolerance_ns"]:
        violations.append("process group did not disappear within the cleanup tolerance")
    stop = control["reason"]
    if stop == "driver_exit":
        stop = result["reported_stop"] or ("driver_failure" if control["returncode"] else "driver_exit")
    checkpoints = (*CHECKPOINTS, 90) if pin["time_budget_ns"] == 90 * NANOSECOND else CHECKPOINTS
    return {
        "implementation": driver, "manifest": manifest, "evaluations": result["evaluations"],
        "counts": result["counts"], "winner": result["winner"] if not violations else None,
        "stop_reason": stop, "interruption": control["launch_error"] or result["interruption"],
        "refit": None, "timings": result["timings"],
        "timed": {
            **control, "ready": ready_ns is not None, "startup_ns": ready_ns - origin if ready_ns else None,
            "elapsed_ns": min(deadline, control["trigger_ns"]) - origin,
            "valid": not violations, "violations": violations, "torn_journals": torn,
            "journals": {**digests, "supervisor": sha((journal_dir / "supervisor.json").read_bytes()),
                         "inputs": sha((journal_dir / "run-inputs.json").read_bytes())},
            "checkpoints": {str(seconds): checkpoint(result["evaluations"], origin + seconds * NANOSECOND)
                            for seconds in checkpoints},
            "host_sha256": fallback.get("host_sha256"),
        },
    }


def verify_record(suite, dataset, driver, seed, run, catalogue):
    from cv_data import read_policy

    pin, _ = read_policy(suite)
    observed = terminal_record(journal_path(suite, dataset, driver, seed), pin, catalogue)
    if observed["timed"]["host_sha256"] is not None:
        require(observed["timed"]["host_sha256"] == sha((suite / "host.json").read_bytes()),
                "Timed host fingerprint changed")
    require(observed == run, f"{dataset}/{driver}-{seed} differs from its timed journal")
    return observed


def suite_inputs(suite, pins):
    from cv_data import CATALOGUE_SHA256, TIMED_DATASETS, load_pins, read_policy
    from graph_catalogue import parse_catalogue

    require(tuple(load_pins(pins)) == TIMED_DATASETS, "Expected the pinned timed datasets")
    pin, policy_sha = read_policy(suite)
    require(pin.get("mode") == "fixed_time", "Expected the fixed-time suite policy")
    catalogue_bytes = (suite / "graph-catalogue.json").read_bytes()
    require(sha(catalogue_bytes) == CATALOGUE_SHA256 == pin["catalogue_sha256"], "Graph catalogue changed")
    return pin, policy_sha, parse_catalogue(catalogue_bytes)


def run_file(suite, dataset, driver, seed):
    return suite / dataset / "runs" / f"{driver}-{seed}.json"


def finalist_window(dataset, arm, trial, restart):
    from cv_data import CROSS_RESTART_ARMS, CROSS_RESTART_MODE, DIVERSITY_MODE, FINALIST_MODE, GATED_MODES, finalist_mode

    mode = finalist_mode(dataset)
    if mode == CROSS_RESTART_MODE:
        require(arm in CROSS_RESTART_ARMS and type(trial) is int and trial == 1
                and type(restart) is int and 1 <= restart <= 5, "Invalid cross-restart window identity")
        return {"dataset": dataset, "arm": arm, "trial": trial, "restart": restart, "driver": "rust",
                "seed": restart, "time_budget_ns": 60 * NANOSECOND}
    shared = "confirmation" if mode == FINALIST_MODE else "shared" if mode in (DIVERSITY_MODE, *GATED_MODES) else None
    arms = (shared,) if mode in GATED_MODES else (shared, "rust", "golem")
    require(shared is not None and arm in arms
            and type(trial) is int and 1 <= trial <= 10 and type(restart) is int and 1 <= restart <= 5,
            "Invalid finalist window identity")
    return {"dataset": dataset, "arm": arm, "trial": trial, "restart": restart,
            "driver": "golem" if arm == "golem" else "rust", "seed": 5 * (trial - 1) + restart,
            "time_budget_ns": (90 if arm != shared and restart == 5 else 60) * NANOSECOND}


def validate_window(window):
    require(isinstance(window, dict) and {"dataset", "arm", "trial", "restart"} <= window.keys(),
            "Missing finalist window identity")
    expected = finalist_window(window["dataset"], window["arm"], window["trial"], window["restart"])
    require(window == expected and type(window["seed"]) is int and type(window["time_budget_ns"]) is int,
            "Finalist window differs from the paired schedule")


def finalist_driver_window(journal, manifest, driver, *, seed=None):
    from cv_data import CROSS_RESTART_MODE, DIVERSITY_MODE, FINALIST_MODE, GATED_MODES, finalist_mode

    inputs_path = journal.path.with_name("run-inputs.json") if journal is not None else None
    inputs = read_json(inputs_path) if inputs_path is not None and inputs_path.exists() else {}
    window = inputs.get("window")
    expected_mode = finalist_mode(manifest.get("dataset_id"))
    mode = manifest.get("suite_profile")
    if expected_mode is not None or mode in (CROSS_RESTART_MODE, FINALIST_MODE, DIVERSITY_MODE, *GATED_MODES):
        require(mode == expected_mode and journal is not None,
                "Finalist split requires its assigned profile and timed window")
    else:
        require(window is None, "Finalist window requires the finalist profile")
        return None
    validate_window(window)
    require(manifest.get("mode") == "fixed_time" and driver == inputs["implementation"] == window["driver"]
            and window["dataset"] == manifest["dataset_id"]
            and (seed is None or seed == window["seed"])
            and window["time_budget_ns"] == journal.deadline_ns - journal.origin_ns
            and inputs["manifest"]["policy_sha256"] == manifest["policy_sha256"],
            "Finalist window differs from the driver or prepared split")
    return window


def _window_stem(window):
    validate_window(window)
    return f"{window['arm']}-{window['trial']:02d}-{window['restart']}"


def window_file(suite, window):
    stem = _window_stem(window)
    return suite / window["dataset"] / "runs" / f"{stem}.json"


def _window_inputs(suite, pin, window, host_sha):
    from cv_data import CROSS_RESTART_MODE, finalist_mode
    from frozen_data import FrozenSplit

    validate_window(window)
    mode = finalist_mode(window["dataset"])
    budget_field = "control_time_budget_ns" if window["time_budget_ns"] == 90 * NANOSECOND else "time_budget_ns"
    require(pin["mode"] == mode and window["dataset"] in pin["datasets"]
            and window["seed"] in pin["seeds"]
            and window["time_budget_ns"] == pin[budget_field],
            "Finalist window disagrees with the pinned suite policy")
    split = FrozenSplit(suite / window["dataset"] / "development" / "split.json").manifest
    require(split["dataset_id"] == window["dataset"] and split["suite_profile"] == mode
            and split["policy_sha256"] == sha((suite / "policy.json").read_bytes()),
            "Finalist split differs from the pinned window")
    driver, seed = window["driver"], window["seed"]
    manifest = _run_manifest(split, pin, driver, seed)
    manifest.update(window=window, suite_profile=split["suite_profile"], time_budget_ns=window["time_budget_ns"])
    inputs = {"implementation": driver, "manifest": manifest, "host_sha256": host_sha, "window": window}
    if mode == CROSS_RESTART_MODE:
        manifest["fit_seed"] = pin["settings"]["fit_seed"]
        refs = []
        if window["arm"] == "cached":
            for restart in range(1, window["restart"]):
                previous = finalist_window(window["dataset"], window["arm"], window["trial"], restart)
                path = window_file(suite, previous)
                require(path.resolve() == path, "Cache predecessor path redirects")
                payload = path.read_bytes()
                timed = json.loads(payload)["timed"]
                if timed["valid"] and timed["ready"]:
                    refs.append({"path": str(path), "sha256": sha(payload), "restart": restart})
        inputs["cache_sources"] = refs
    return inputs


def execute_window(args, pin, catalogue, window, host_sha):
    suite = args.suite
    stem = _window_stem(window)
    inputs = _window_inputs(suite, pin, window, host_sha)
    require(host_sha == sha((suite / "host.json").read_bytes()), "Timed host fingerprint changed")
    budget = {**pin, "time_budget_ns": window["time_budget_ns"]}
    return _launch_window(args, budget, catalogue, inputs, suite / window["dataset"] / "development",
                          suite / window["dataset"] / "journals" / stem, window_file(suite, window))


def replay_window(suite, pin, catalogue, window, run=None):
    stem = _window_stem(window)
    journal_dir = suite / window["dataset"] / "journals" / stem
    inputs = _window_inputs(suite, pin, window, sha((suite / "host.json").read_bytes()))
    require(read_json(journal_dir / "run-inputs.json") == inputs, "Finalist window inputs changed")
    observed = terminal_record(journal_dir, {**pin, "time_budget_ns": window["time_budget_ns"]}, catalogue)
    if run is None:
        run = read_json(window_file(suite, window))
    require(observed == run, f"{window['dataset']}/{stem} differs from its timed journal")
    return observed


def _run_manifest(split, pin, driver, seed):
    manifest = {key: split[key] for key in ("dataset_id", "profile", "frozen_split_sha256", "folds_sha256",
                                            "policy_sha256")}
    manifest.update(search_seed=seed, search_policy=pin[f"{driver}_policy"], catalogue_sha256=pin["catalogue_sha256"])
    if driver == "rust":
        manifest["rust_binary_sha256"] = pin["rust_binary_sha256"]
    return manifest


def _launch_window(args, pin, catalogue, inputs, development, journal_dir, output):
    driver, seed = inputs["implementation"], inputs["manifest"]["search_seed"]
    require(not output.exists(), "The timed run already exists")
    journal_dir.mkdir(parents=True)
    output.parent.mkdir(exist_ok=True)
    write_json(journal_dir / "run-inputs.json", inputs)
    if driver == "rust":
        cmd = [str(args.rust_binary.resolve()), "--python", sys.executable, "--search-policy", pin["rust_policy"]]
    else:
        cmd = [sys.executable, "-B", str(Path(__file__).with_name("baseline.py"))]
    cmd.extend(["--fedot-root", str(args.fedot_root), "--golem-root", str(args.golem_root),
                "--split-manifest", str(development / "split.json"), "--cv-folds", str(development / "folds.json"),
                "--branching-catalogue", str(args.suite.resolve() / "graph-catalogue.json"), "--seed", str(seed),
                "--output", str(journal_dir / "driver-report.json")])
    control = supervise(cmd, journal_dir, pin["time_budget_ns"], pin["shutdown_tolerance_ns"])
    terminal = terminal_record(journal_dir, pin, catalogue)
    write_json(output, terminal)
    require(control["group_gone"], "Process group still exists after timed search")
    return terminal


def audit(args):
    from cv_data import TIMED_DATASETS
    from cv_benchmark import validate_evaluation
    from frozen_data import FrozenSplit
    from cv_data import cv_folds
    from cv_benchmark import fold_manifest
    import numpy as np

    pin, policy_sha, catalogue = suite_inputs(args.suite, args.pins)
    work = []
    for dataset in TIMED_DATASETS:
        development = args.suite / dataset / "development"
        frozen = FrozenSplit(development / "split.json")
        folds = fold_manifest(cv_folds(frozen, development / "folds.json", args.pins))
        targets = np.full(frozen.manifest["n_rows"], -1)
        targets[frozen.manifest["splits"]["development"]] = frozen.partition("development")[1]
        for seed in range(1, args.through + 1):
            for driver in (("rust", "golem") if seed % 2 else ("golem", "rust")):
                path = run_file(args.suite, dataset, driver, seed)
                run = verify_record(args.suite, dataset, driver, seed, read_json(path), catalogue)
                require(run["manifest"]["policy_sha256"] == policy_sha, "Run policy differs from the suite")
                if args.through == 1:
                    require(run["timed"]["valid"] and (run["timed"]["ready"] or run["stop_reason"] == "deadline"),
                            f"Seed 1 timing gate failed for {dataset}/{driver}")
                for row in run["evaluations"]:
                    validate_evaluation(row, folds, targets, len(row["graph"]["nodes"]),
                                        frozen.manifest["n_classes"], f"{dataset}/{driver}-{seed}")
                work.append({"dataset": dataset, "driver": driver, "seed": seed, "sha256": sha(path.read_bytes()),
                             "origin_ns": run["timed"]["origin_ns"], "finished_ns": run["timed"]["finished_ns"],
                             "valid": run["timed"]["valid"], "counts": run["counts"]})
    ordered = sorted(work, key=lambda item: item["origin_ns"])
    expected = [(dataset, driver, seed) for seed in range(1, args.through + 1)
                for dataset in TIMED_DATASETS for driver in (("rust", "golem") if seed % 2 else ("golem", "rust"))]
    require([(item["dataset"], item["driver"], item["seed"]) for item in ordered] == expected
            and all(a["finished_ns"] <= b["origin_ns"] for a, b in zip(ordered, ordered[1:])),
            "Timed run order or process overlap differs from the schedule")
    checks = args.suite / "checks"
    checks.mkdir(exist_ok=True)
    output = checks / ("seed1-audit.json" if args.through == 1 else "all-run-audit.json")
    write_json(output, {"policy_sha256": policy_sha, "runs": ordered})
    print(output)


def run(args):
    from cv_benchmark import fold_manifest, validate_starter
    from cv_data import TIMED_DATASETS, cv_folds
    from frozen_data import FrozenSplit
    import numpy as np

    suite, dataset, driver, seed = args.suite.resolve(), args.dataset, args.driver, args.seed
    pin, policy_sha, catalogue = suite_inputs(suite, args.pins)
    require(dataset in TIMED_DATASETS and seed in pin["seeds"], "Unknown timed dataset or seed")
    require(sha(args.rust_binary.read_bytes()) == pin["rust_binary_sha256"], "Timed executable changed")
    require(all((suite / item / "starter.json").is_file() and not (suite / item / "sealed").exists()
                for item in TIMED_DATASETS), "Both parity receipts and isolated holdouts are required")
    with (suite / "timed.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(not (suite / "selection.json").exists(), "The suite selection is already frozen")
        host_sha = pin_host(suite)
        if seed > 1:
            seed_audit = read_json(suite / "checks" / "seed1-audit.json")
            require(seed_audit["policy_sha256"] == policy_sha and len(seed_audit["runs"]) == 4
                    and all(item["valid"] and item["seed"] == 1 and sha(
                        run_file(suite, item["dataset"], item["driver"], 1).read_bytes()) == item["sha256"]
                            for item in seed_audit["runs"]), "Both seed 1 pairs must pass before remaining searches")
        development = suite / dataset / "development"
        frozen = FrozenSplit(development / "split.json")
        split = frozen.manifest
        folds = fold_manifest(cv_folds(frozen, development / "folds.json", args.pins))
        targets = np.full(split["n_rows"], -1)
        targets[split["splits"]["development"]] = frozen.partition("development")[1]
        validate_starter(suite, split, folds, catalogue, targets)
        inputs = {"implementation": driver, "manifest": _run_manifest(split, pin, driver, seed), "host_sha256": host_sha}
        terminal = _launch_window(args, pin, catalogue, inputs, development, journal_path(suite, dataset, driver, seed),
                                  run_file(suite, dataset, driver, seed))
        print(f"{dataset} {driver} seed {seed} {terminal['stop_reason']} {terminal['counts']}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "audit"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--suite", type=Path, required=True)
        cmd.add_argument("--pins", type=Path, required=True)
        if name == "run":
            cmd.add_argument("--dataset", required=True)
            cmd.add_argument("--driver", choices=("rust", "golem"), required=True)
            cmd.add_argument("--seed", type=int, required=True)
            for flag in ("rust-binary", "fedot-root", "golem-root"):
                cmd.add_argument(f"--{flag}", type=Path, required=True)
        else:
            cmd.add_argument("--through", type=int, choices=(1, 10), required=True)
    args = parser.parse_args()
    {"run": run, "audit": audit}[args.command](args)


if __name__ == "__main__":
    main()
