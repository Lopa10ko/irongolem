from collections import Counter
from statistics import mean, median

from branching_benchmark import fmt, gain_kind
from cv_benchmark import interval_direction, paired_bounds, score_frozen, verified_scores

POLICIES = {"confirmation": "Rust with confirmation", "rust": "Current Rust", "golem": "Native GOLEM"}
TRIALS = range(1, 11)
PRIMARY = {"Confirmation vs current Rust": ("confirmation", "rust"),
           "Confirmation vs GOLEM": ("confirmation", "golem"),
           "Confirmation vs best starter": ("confirmation", "starter")}
CONTRASTS = PRIMARY | {"Confirmation vs provisional CV": ("confirmation", "provisional")}
COVERAGE = ("attempted", "successful", "distinct_graphs", "distinct_predictions")
WORK = ("reused", "failed", "incomplete", "late", "root_fit_invocations", "unknown_root_fits", "node_fits")


def score(args, selection, receipt, splits, catalogue):
    from finalist_data import open_confirmation

    score_frozen(args, selection, receipt, splits, catalogue, args.holdout_root,
                 read_confirmation=lambda manifest: open_confirmation(args.reserve_root, manifest))


def mean_median(values, *, delta=False):
    return f"{fmt(mean(values), delta=delta)} / {fmt(median(values), delta=delta)}" if values else "—"


def counts_text(counts, keys):
    return " / ".join(str(counts[key]) for key in keys)


def write_summaries(lines, trial_runs, scores, starter):
    lines.extend(["", "### Mean and median per trial", "",
                  "| Policy | Valid trials | F1 available | Test F1 | Admitted | Completed | Distinct graphs | "
                  "Distinct CV vectors | Confirmed search root fits |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for arm, title in POLICIES.items():
        eligible = [runs[arm] for runs in trial_runs if runs[arm]["valid_timing"]]
        values = [value[arm] for value in scores if value[arm] is not None]
        stats = [mean_median([run["counts"][key] for run in eligible]) for key in (*COVERAGE, "root_fit_invocations")]
        lines.append(f"| {title} | {len(eligible)} | {len(values)} | {mean_median(values)} | {' | '.join(stats)} |")
    provisional = [row["provisional"] for row in scores if row["provisional"] is not None]
    lines.append(f"| Provisional Rust CV winner | — | {len(provisional)} | {mean_median(provisional)} | — | — | — | — | — |")
    lines.append(f"| Best starter | — | {int(starter is not None)} | {fmt(starter)} | — | — | — | — | — |")
    lines.extend(["", "| Policy | Reused | Failed | Incomplete | Late | Unknown root fits | Node fits |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for arm, title in POLICIES.items():
        eligible = [runs[arm]["counts"] for runs in trial_runs if runs[arm]["valid_timing"]]
        stats = [mean_median([counts[key] for counts in eligible]) for key in WORK if key != "root_fit_invocations"]
        lines.append(f"| {title} | {' | '.join(stats)} |")
    lines.extend(["", "### Last 30 seconds and confirmation work", "",
                  "The search-only controls' 300-second checkpoint is the prefix of their five search windows.", "",
                  "| Control | Valid trials | Mean / median completed by 300 s | Mean / median distinct graphs by 300 s | "
                  "Mean / median distinct CV vectors by 300 s |", "| --- | ---: | ---: | ---: | ---: |"])
    for arm in ("rust", "golem"):
        checkpoints = [runs[arm]["checkpoints"]["300"] for runs in trial_runs if runs[arm]["valid_timing"]]
        values = [mean_median([row[key] for row in checkpoints]) for key in (
            "successful", "distinct_graphs", "distinct_predictions",
        )]
        lines.append(f"| {POLICIES[arm]} | {len(checkpoints)} | {' | '.join(values)} |")
    stages = [runs["confirmation"]["confirmation"] for runs in trial_runs if runs["confirmation"]["valid_timing"]]
    lines.extend(["", "| Valid trials | Shortlisted | Admitted | Completed | Failed | Incomplete | Late | "
                  "Confirmed root fits | Unknown root fits | Node fits |",
                  "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
    values = [mean_median([row[key] for row in stages]) for key in ("shortlisted", "attempted", "successful", *WORK[1:])]
    lines.append(f"| {len(stages)} | {' | '.join(values)} |")


def write_trial_work(lines, trial_runs, scores, test_groups):
    lines.extend(["", "### Terminal work", "",
                  f"Holdout uncertainty is sampled across {len(set(test_groups))} groups.", "",
                  "| Trial | Policy | Admitted / completed / distinct graphs / distinct CV vectors | "
                  "Reused / failed / incomplete / late / confirmed / unknown root fits / node fits | "
                  "Shortlisted / confirmation admitted / completed / failed / incomplete / late / confirmed / "
                  "unknown root fits / node fits | Confirmation outcome | Weighted test F1 | Timing |",
                  "| ---: | --- | ---: | ---: | ---: | --- | ---: | --- |"])
    for trial, (runs, values) in enumerate(zip(trial_runs, scores, strict=True), 1):
        for arm, title in POLICIES.items():
            run = runs[arm]
            counts = run["counts"]
            stage = run.get("confirmation")
            counts_confirmation = status = "—"
            if stage is not None:
                counts_confirmation = counts_text(stage, ("shortlisted", "attempted", "successful", *WORK[1:]))
                status = "CV fallback" if stage["fallback"] else "confirmed"
                if stage.get("reason"):
                    reason = stage["reason"].replace("\n", " ").replace("|", "\\|")
                    status += f" ({reason})"
            timing = "valid" if run["valid_timing"] else "invalid"
            lines.append(f"| {trial} | {title} | {counts_text(counts, COVERAGE)} | {counts_text(counts, WORK)} | "
                         f"{counts_confirmation} | {status} | {fmt(values[arm])} | {timing} |")

    lines.extend(["", "<details>", "<summary>Search restart counts</summary>", "",
                  "| Trial | Policy | Restart | Seed | Admitted / completed / distinct graphs / distinct CV vectors | "
                  "Reused / failed / incomplete / late / confirmed / unknown root fits / node fits |",
                  "| ---: | --- | ---: | ---: | ---: | ---: |"])
    for trial, runs in enumerate(trial_runs, 1):
        for arm, title in POLICIES.items():
            for restart in runs[arm]["restarts"]:
                counts = restart["counts"]
                lines.append(f"| {trial} | {title} | {restart['restart']} | {restart['seed']} | "
                             f"{counts_text(counts, COVERAGE)} | {counts_text(counts, WORK)} |")
    lines.extend(["", "</details>"])


def write_contrasts(lines, scores, pairs, heldout, predictions, starter):
    effects = {name: [row[left] - row[right] if row[left] is not None and row[right] is not None else None
                      for row in scores] for name, (left, right) in CONTRASTS.items()}
    complete = {name: PRIMARY[name] for name in PRIMARY if all(delta is not None for delta in effects[name])}
    bounds = paired_bounds(heldout["targets"], {gid: row["labels"] for gid, row in predictions["graphs"].items()
                                               if "labels" in row}, starter, pairs, groups=heldout["groups"],
                           contrasts=complete, two_sided=True) if complete else {}
    lines.extend(["", "### Paired held-out F1 differences", "",
                  "| Trial | " + " | ".join(CONTRASTS) + " |", "| ---: | " + " | ".join(["---:"] * len(CONTRASTS)) + " |"])
    for i, trial in enumerate(TRIALS):
        lines.append(f"| {trial} | " + " | ".join(fmt(effects[name][i], delta=True) for name in CONTRASTS) + " |")
    lines.extend(["", "| Contrast | Wins / ties / losses / unavailable | Mean / median paired difference | Adjusted interval |",
                  "| --- | ---: | ---: | --- |"])
    for name, values in effects.items():
        tally = Counter(map(gain_kind, values))
        available = [value for value in values if value is not None]
        interval = bounds.get(name)
        horizon = f"[{interval[0]:+.10f}, {interval[1]:+.10f}] ({interval_direction(interval)})" if interval else (
            "unavailable" if name in PRIMARY else "descriptive"
        )
        lines.append(f"| {name} | {counts_text(tally, ('win', 'tie', 'loss', 'unavailable'))} | "
                     f"{mean_median(available, delta=True)} | {horizon} |")
    return bounds


def report(selection, receipt, splits, scores, predictions):
    lines = ["# FEDOT finalist confirmation benchmark", "", f"Selection SHA-256 `{receipt}`.", "",
             "Each policy received 330 seconds per trial. F1 is weighted on the 0–1 scale. Cells with two statistics "
             "show the mean followed by the median. Invalid timing remains in the terminal record and is excluded "
             "from summaries. A completed confirmation is one held-out development evaluation."]
    intervals = {}
    for dataset, split in splits.items():
        frozen, heldout = selection["datasets"][dataset], scores[dataset]
        parts = split.manifest["splits"]
        lines.extend(["", f"## {split.manifest['dataset']}", "", f"{len(parts['development'])} search rows, "
                      f"{len(parts['confirmation'])} confirmation rows, and {len(parts['test'])} holdout rows."])
        starter = frozen["starter"]["graph_id"]
        trial_runs, trial_f1, pairs = [], [], []
        arms = (*POLICIES, "provisional")
        graph_f1 = {gid: row.get("independent_test_f1") for gid, row in heldout["graphs"].items()}
        for trial in TRIALS:
            runs = {arm: frozen["runs"][f"{arm}-{trial}.json"] for arm in arms}
            pair = {arm: run["winner"]["graph_id"] if run["valid_timing"] and run["winner"] is not None else None
                    for arm, run in runs.items()}
            trial_runs.append(runs)
            pairs.append(pair)
            trial_f1.append({arm: graph_f1.get(gid) for arm, gid in pair.items()} | {"starter": graph_f1[starter]})
        comparable = [pair for pair in pairs if pair["confirmation"] is not None and pair["provisional"] is not None]
        changed = sum(pair["confirmation"] != pair["provisional"] for pair in comparable)
        lines.append(f"Confirmation chose a different graph from the provisional CV choice in {changed} of "
                     f"{len(comparable)} comparable trials.")
        write_summaries(lines, trial_runs, trial_f1, graph_f1[starter])
        write_trial_work(lines, trial_runs, trial_f1, heldout["groups"])
        intervals[dataset] = write_contrasts(lines, trial_f1, pairs, heldout, predictions[dataset], starter)
        for gid, row in heldout["graphs"].items():
            if error := row.get("error"):
                message = error["message"].replace("\n", " ")
                lines.append(f"- Held-out graph `{gid}` failed during {error['stage']} ({message}).")

    lines.extend(["", "## Reliability decision", "",
                  "Bootstrap intervals use 10,000 shared paired-trial and group draws with seed 104729. Two-sided "
                  "intervals use linear percentiles at 0.05 / (2 × 6) and its complement across six primary comparisons.", ""])
    for name in PRIMARY:
        gain = "reliable gain" if all(intervals[key].get(name, (0, 0))[0] > 0 for key in splits) else "unestablished"
        lines.append(f"- {name} **{gain}** across both datasets.")
    return "\n".join(lines) + "\n"


def compare(args, selection, receipt, splits):
    scores, predictions = verified_scores(args.suite, selection, receipt, splits)
    output = args.suite / "comparison.md"
    output.write_text(report(selection, receipt, splits, scores, predictions), encoding="utf-8")
    print(output)
