import argparse
import hashlib
import json
import stat
from collections import Counter
from pathlib import Path


def load(path, checksum=None):
    data = path.read_bytes()
    if checksum is not None:
        assert hashlib.sha256(data).hexdigest() == checksum, path
    return json.loads(data)


def journal(path, checksum):
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == checksum, path
    return [json.loads(line) for line in data.splitlines() if line.strip()]


def fitness(targets, predictions):
    actual, predicted = Counter(targets), Counter(predictions)
    hits = Counter(a for a, b in zip(targets, predictions, strict=True) if a == b)
    return -sum(2 * hits[c] * support / (support + predicted[c])
                for c, support in actual.items()) / len(targets)


def validate_block(base, arm, frozen_runs, records, current_scores):
    earlier = {}
    graphs, vectors = set(), set()
    work = Counter()
    matched_control_hits = 0
    for restart in range(1, 6):
        stem = f"{arm}-01-{restart}"
        receipt = records[arm, restart]
        run = load(base / "runs" / f"{stem}.json", receipt["run_sha256"])
        clock = run["timed"]
        assert clock["valid"] and clock["ready"] and clock["group_gone"]
        origin, cutoff = clock["origin_ns"], clock["deadline_ns"]
        assert cutoff - origin == 60_000_000_000
        manifest = run["manifest"]
        assert manifest["window"]["seed"] == restart
        worker = base / "journals" / stem / "worker.jsonl"
        events = journal(worker, clock["journals"]["worker"]) if worker.exists() else []
        started = {(e["id"], e["fold"]) for e in events if e["kind"] == "fold_start" and e["at_ns"] < cutoff}
        ended = {(e["id"], e["fold"]): e for e in events if e["kind"] == "fold_end" and e["at_ns"] <= cutoff}
        fits = sum(e["root_fit_invoked"] for e in ended.values())
        node_fits = sum(e["node_fits"] for e in ended.values())
        assert (fits, node_fits, len(started - ended.keys())) == (
            run["counts"]["root_fit_invocations"], run["counts"]["node_fits"], run["counts"]["unknown_root_fits"])
        hits, fresh = 0, {}
        for row in run["evaluations"]:
            if "fitness" not in row:
                continue
            assert origin <= row["admitted_ns"] < cutoff and row["admitted_ns"] <= row["completed_ns"] <= cutoff
            folds = tuple((f["fit_rows_sha256"], f["score_rows_sha256"], tuple(f["labels"]), f["fitness"])
                          for f in row["folds"])
            graph = row["graph_id"]
            signature = (graph, row["payload_sha256"], row["fitness"], folds)
            source = row.get("cache_source")
            if source is not None:
                assert arm == "cached" and 1 <= source["restart"] < restart
                expected = earlier[source["restart"], source["id"]]
                assert (graph, source["payload_sha256"], row["fitness"], folds) == expected
                assert not any((row["id"], i) in started for i in range(5))
                assert all(not f["root_fit_invoked"] and f["node_fits"] == 0 for f in row["folds"])
                if graph in current_scores:
                    assert current_scores[graph] == (row["fitness"], folds)
                    matched_control_hits += 1
                hits += 1
            else:
                fresh[restart, row["id"]] = signature
                assert all(ended[row["id"], i]["root_fit_invoked"] for i in range(5))
                if arm == "rust":
                    measured = (row["fitness"], folds)
                    assert current_scores.setdefault(graph, measured) == measured
            graphs.add(graph)
            vectors.add(tuple(label for f in folds for label in f[2]))
        assert (hits, len(fresh)) == (run["counts"]["cache_hits"], run["counts"]["fresh_successful"])
        earlier.update(fresh)
        work.update(run["counts"])
        assert frozen_runs["restarts"][restart - 1]["sha256"] == receipt["run_sha256"]
    assert arm != "cached" or 0 < matched_control_hits <= work["cache_hits"]
    work["distinct_graphs"], work["distinct_predictions"] = len(graphs), len(vectors)
    assert work == frozen_runs["counts"]
    return dict(work), matched_control_hits


def validate_confirmation(base, arm, phase, frozen):
    directory = base / "confirmations" / "01" / arm
    record = load(directory / "confirmation.json", frozen["confirmation_sha256"])
    timing = record["timing"]
    assert record["valid_timing"] and timing["group_gone"] and not record["counts"]["fallback"]
    assert timing["deadline_ns"] - timing["origin_ns"] + frozen["confirmation"]["shortlist_ns"] == 30_000_000_000
    events = journal(directory / "driver.jsonl", record["journal"]["files"]["driver.jsonl"])
    reserve, = (entry for entry in events if entry["kind"] == "reserve")
    assert reserve["opened_unix_ns"] >= phase["frozen_at_unix_ns"]
    cutoff = timing["deadline_ns"]
    fit_events = [e for e in events if e["kind"] == "fit_end" and e["at_ns"] <= cutoff]
    assert sum(e["root_fit_invoked"] for e in fit_events) == record["counts"]["root_fit_invocations"] <= 4
    scored = [out for out in record["outcomes"] if "fitness" in out]
    assert len(scored) == record["counts"]["successful"]
    for row in scored:
        assert row["completed_ns"] <= cutoff
        assert abs(fitness(reserve["targets"], row["labels"]) - row["fitness"]) <= 1e-8
    best = min(scored, key=lambda row: (row["fitness"], row["id"]))
    starter, = (r["fitness"] for r in scored if r["id"] == 0)
    assert {k: best[k] for k in ("fitness", "graph_id", "id")} == record["winner"] == frozen["winner"]
    assert starter == frozen["reserve_starter"]
    return {"reserve_f1": -best["fitness"], "starter_f1": -starter,
            "root_fits": record["counts"]["root_fit_invocations"]}


def audit(suite, holdout, seal_log):
    # Check permissions without traversing the holdout or opening its contents.
    assert stat.S_IMODE(holdout.stat().st_mode) == 0
    modes = seal_log.read_text().splitlines()
    assert len(modes) == 2 and modes[0] == modes[1] and modes[0].startswith("d--------- ")
    assert modes[0].split(maxsplit=1)[1] == str(holdout.resolve())
    assert all(not (suite / name).exists() for name in ("test-refits.json", "test-predictions.json", "test-results.json"))
    selection_sha = (suite / "selection.sha256").read_text().strip()
    selection = load(suite / "selection.json", selection_sha)
    phase = load(suite / "shortlists.json", selection["shortlist_sha256"])
    search_sha = (suite / "checks/search-through-1.sha256").read_text().strip()
    assert search_sha == phase["search_audit_sha256"]
    search = load(suite / "checks/search-through-1.json", search_sha)
    assert len(search["windows"]) == 20
    assert len(phase["shortlists"]) == 4 and len(selection["datasets"]) == 2
    assert selection["frozen_at_unix_ns"] >= phase["frozen_at_unix_ns"]
    result = {"selection_sha256": selection_sha, "verified_decisions": 4, "holdouts_sealed": True, "datasets": {}}
    for dataset, cohort in selection["datasets"].items():
        records = {(w["window"]["arm"], w["window"]["restart"]): w for w in search["windows"]
                   if w["window"]["dataset"] == dataset}
        scores = {}
        current_scores = {}
        for arm in ("rust", "cached"):
            frozen = cohort["runs"][f"{arm}-1.json"]
            short_path = suite / dataset / "shortlists" / "01" / arm / "shortlist.json"
            short = load(short_path, phase["shortlists"][f"{dataset}/1/{arm}"])
            assert frozen["shortlist_sha256"] == phase["shortlists"][f"{dataset}/1/{arm}"]
            assert short["candidates"][0]["graph_id"] == cohort["starter"]["graph_id"]
            counts, matched = validate_block(suite / dataset, arm, frozen, records, current_scores)
            scores[arm] = validate_confirmation(suite / dataset, arm, phase, frozen) | {
                "search": counts, "hits_checked_against_control_fits": matched,
            }
        assert scores["rust"]["starter_f1"] == scores["cached"]["starter_f1"]
        result["datasets"][dataset] = scores
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", type=Path, required=True)
    parser.add_argument("--holdout-root", type=Path, required=True)
    parser.add_argument("--seal-log", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.suite, args.holdout_root, args.seal_log), indent=2, sort_keys=True))
