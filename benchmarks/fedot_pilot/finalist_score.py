from collections import Counter
from statistics import mean, median

from branching_benchmark import fmt, gain_kind
from cv_benchmark import interval_direction, paired_bounds, score_frozen, verified_scores
from cv_data import BLOCKED_PROMOTIONS_MODE, CROSS_RESTART_ARMS, CROSS_RESTART_MODE, DIVERSITY_MODE, PERMANENT_SEAL_MODES, QUALITY_GATE_MODE
from finalist_confirmation import ALLOWANCE_NS, CV_MARGIN
from timed import require

POLICIES = {"confirmation": "Rust with confirmation", "rust": "Current Rust", "golem": "Native GOLEM"}
TRIALS = range(1, 11)
PRIMARY = {"Confirmation vs current Rust": ("confirmation", "rust"),
           "Confirmation vs GOLEM": ("confirmation", "golem"),
           "Confirmation vs best starter": ("confirmation", "starter")}
CONTRASTS = PRIMARY | {"Confirmation vs provisional CV": ("confirmation", "provisional")}
DIVERSITY_POLICIES = {"existing": "Rust with existing shortlist", "diversity": "Rust with diversity-aware shortlist",
                      "rust": POLICIES["rust"], "golem": POLICIES["golem"]}
DIVERSITY_PRIMARY = {"Diversity vs existing shortlist": ("diversity", "existing"),
                     "Diversity vs current Rust": ("diversity", "rust"),
                     "Diversity vs GOLEM": ("diversity", "golem"),
                     "Diversity vs best starter": ("diversity", "starter")}
DIVERSITY_CONTRASTS = DIVERSITY_PRIMARY | {"Diversity vs provisional CV": ("diversity", "provisional")}
GATE_POLICIES = {"reserve-only": "Reserve-only", "cv-gated": "CV-gated"}
GATE_CONTRAST = "CV-gated vs reserve-only"
GATE_CONTRASTS = {GATE_CONTRAST: ("cv-gated", "reserve-only")}
COVERAGE = ("attempted", "successful", "distinct_graphs", "distinct_predictions")
WORK = ("reused", "failed", "incomplete", "late", "root_fit_invocations", "unknown_root_fits", "node_fits")


def score(args, selection, receipt, splits, catalogue):
    require(selection.get("suite_profile") not in PERMANENT_SEAL_MODES, "This benchmark keeps holdouts sealed")
    from finalist_data import open_confirmation

    score_frozen(args, selection, receipt, splits, catalogue, args.holdout_root,
                 read_confirmation=lambda manifest: open_confirmation(args.reserve_root, manifest))


def mean_median(values, *, delta=False):
    return f"{fmt(mean(values), delta=delta)} / {fmt(median(values), delta=delta)}" if values else "—"


def counts_text(counts, keys):
    return " / ".join(str(counts[key]) for key in keys)


def write_summaries(lines, trial_runs, scores, starter, *, policies=POLICIES):
    lines.extend(["", "### Mean and median per trial", "",
                  "| Policy | Valid trials | F1 available | Test F1 | Admitted | Completed | Distinct graphs | "
                  "Distinct CV vectors | Confirmed search root fits |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for arm, title in policies.items():
        eligible = [runs[arm] for runs in trial_runs if runs[arm]["valid_timing"]]
        values = [value[arm] for value in scores if value[arm] is not None]
        stats = [mean_median([run["counts"][key] for run in eligible]) for key in (*COVERAGE, "root_fit_invocations")]
        lines.append(f"| {title} | {len(eligible)} | {len(values)} | {mean_median(values)} | {' | '.join(stats)} |")
    provisional = [row["provisional"] for row in scores if row["provisional"] is not None]
    lines.append(f"| Provisional Rust CV winner | — | {len(provisional)} | {mean_median(provisional)} | — | — | — | — | — |")
    lines.append(f"| Best starter | — | {int(starter is not None)} | {fmt(starter)} | — | — | — | — | — |")
    lines.extend(["", "| Policy | Reused | Failed | Incomplete | Late | Unknown root fits | Node fits |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for arm, title in policies.items():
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
    shared = "existing" in policies
    lines.extend(["", ("| Policy " if shared else "")
                  + "| Valid trials | Shortlisted | Admitted | Completed | Failed | Incomplete | Late | "
                  "Confirmed root fits | Unknown root fits | Node fits |",
                  ("| --- " if shared else "") + "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for arm in ("existing", "diversity") if shared else ("confirmation",):
        stages = [runs[arm]["confirmation"] for runs in trial_runs if runs[arm]["valid_timing"]]
        values = [mean_median([row[key] for row in stages])
                  for key in ("shortlisted", "attempted", "successful", *WORK[1:])]
        prefix = f"| {policies[arm]} " if shared else ""
        lines.append(f"{prefix}| {len(stages)} | {' | '.join(values)} |")


def write_trial_work(lines, trial_runs, scores, test_groups, *, policies=POLICIES):
    lines.extend(["", "### Terminal work", "",
                  f"Holdout uncertainty is sampled across {len(set(test_groups))} groups.", "",
                  "| Trial | Policy | Admitted / completed / distinct graphs / distinct CV vectors | "
                  "Reused / failed / incomplete / late / confirmed / unknown root fits / node fits | "
                  "Shortlisted / confirmation admitted / completed / failed / incomplete / late / confirmed / "
                  "unknown root fits / node fits | Confirmation outcome | Weighted test F1 | Timing |",
                  "| ---: | --- | ---: | ---: | ---: | --- | ---: | --- |"])
    for trial, (runs, values) in enumerate(zip(trial_runs, scores, strict=True), 1):
        for arm, title in policies.items():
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

    shared = "existing" in policies or "reserve-only" in policies
    if "reserve-only" in policies:
        physical_policies = {"reserve-only": "Shared Rust"}
    elif shared:
        physical_policies = {"existing": "Shared Rust", "rust": policies["rust"], "golem": policies["golem"]}
    else:
        physical_policies = policies
    lines.extend(["", "<details>", "<summary>Search restart counts</summary>", "",
                  "| Trial | Policy | Restart | Seed | Admitted / completed / distinct graphs / distinct CV vectors | "
                  "Reused / failed / incomplete / late / confirmed / unknown root fits / node fits |"
                  + (" Elapsed / allocated / cleanup seconds |" if shared else ""),
                  "| ---: | --- | ---: | ---: | ---: | ---: |" + (" ---: |" if shared else "")])
    for trial, runs in enumerate(trial_runs, 1):
        for arm, title in physical_policies.items():
            for restart in runs[arm]["restarts"]:
                counts = restart["counts"]
                time = " / ".join(seconds(restart[key]) for key in ("elapsed_ns", "allocated_ns", "cleanup_ns")) if shared else ""
                lines.append(f"| {trial} | {title} | {restart['restart']} | {restart['seed']} | "
                             f"{counts_text(counts, COVERAGE)} | {counts_text(counts, WORK)} |"
                             + (f" {time} |" if shared else ""))
    lines.extend(["", "</details>"])


def write_contrasts(lines, scores, pairs, heldout, predictions, starter, *, primary=PRIMARY, contrasts=CONTRASTS,
                    family_size=6):
    effects = {name: [row[left] - row[right] if row[left] is not None and row[right] is not None else None
                      for row in scores] for name, (left, right) in contrasts.items()}
    complete = {name: primary[name] for name in primary if all(delta is not None for delta in effects[name])}
    bounds = paired_bounds(heldout["targets"], {gid: row["labels"] for gid, row in predictions["graphs"].items()
                                               if "labels" in row}, starter, pairs, groups=heldout["groups"],
                           contrasts=complete, two_sided=True, family_size=family_size) if complete else {}
    lines.extend(["", "### Paired held-out F1 differences", "",
                  "| Trial | " + " | ".join(contrasts) + " |", "| ---: | " + " | ".join(["---:"] * len(contrasts)) + " |"])
    for i, trial in enumerate(TRIALS):
        lines.append(f"| {trial} | " + " | ".join(fmt(effects[name][i], delta=True) for name in contrasts) + " |")
    lines.extend(["", "| Contrast | Wins / ties / losses / unavailable | Mean / median paired difference | Adjusted interval |",
                  "| --- | ---: | ---: | --- |"])
    for name, values in effects.items():
        tally = Counter(map(gain_kind, values))
        available = [value for value in values if value is not None]
        interval = bounds.get(name)
        horizon = f"[{interval[0]:+.10f}, {interval[1]:+.10f}] ({interval_direction(interval)})" if interval else (
            "unavailable" if name in primary else "descriptive"
        )
        lines.append(f"| {name} | {counts_text(tally, ('win', 'tie', 'loss', 'unavailable'))} | "
                     f"{mean_median(available, delta=True)} | {horizon} |")
    return bounds


def seconds(value_ns):
    return fmt(value_ns / 1_000_000_000)


def write_diversity(lines, trial_runs, pairs, predictions, starter):
    arms = ("existing", "diversity")
    lines.extend(["", "### Prediction diversity", "",
                  "Disagreement is the fraction of labels that differ between two row-aligned prediction vectors.",
                  "Each disagreement summary gives the mean / median of the per-trial minimum or median.", "",
                  "| Policy | Starter selected / valid trials | CV fallback / valid trials | Distinct reserve vectors | "
                  "CV minimum disagreement | CV median disagreement | Reserve minimum disagreement | Reserve median disagreement |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for arm in arms:
        eligible = [runs[arm] for runs in trial_runs if runs[arm]["valid_timing"]]
        stages = [run["confirmation"] for run in eligible]
        started = sum(run["winner"] is not None and run["winner"]["graph_id"] == starter for run in eligible)
        fallback = sum(stage["fallback"] for stage in stages)
        statistics = [mean_median([stage["distinct_predictions"] for stage in stages])]
        statistics.extend(mean_median([stat(stage[key]) for stage in stages if stage[key]])
                          for key in ("cv_disagreements", "reserve_disagreements") for stat in (min, median))
        lines.append(f"| {DIVERSITY_POLICIES[arm]} | {started} / {len(eligible)} | {fallback} / {len(eligible)} | "
                     f"{' | '.join(statistics)} |")

    lines.extend(["", "Paired differences are diversity minus existing. A pair is eligible when both arms scored "
                  "their complete shortlists of equal size and both trials have valid timing.", "",
                  "| Comparable trials | Distinct reserve vectors | Minimum reserve disagreement | Median reserve disagreement |",
                  "| ---: | ---: | ---: | ---: |"])
    complete = []
    for runs in trial_runs:
        existing, diversity = (runs[arm]["confirmation"] for arm in arms)
        if (all(runs[arm]["valid_timing"] for arm in arms)
                and 0 < existing["shortlisted"] == existing["successful"] == diversity["shortlisted"] == diversity["successful"]):
            complete.append((existing, diversity))
    statistics = [mean_median([new["distinct_predictions"] - old["distinct_predictions"] for old, new in complete], delta=True)]
    statistics.extend(mean_median([stat(new["reserve_disagreements"]) - stat(old["reserve_disagreements"])
                                   for old, new in complete if old["reserve_disagreements"] and new["reserve_disagreements"]],
                                  delta=True) for stat in (min, median))
    lines.append(f"| {len(complete)} | {' | '.join(statistics)} |")

    lines.extend(["", "| Policy | Trials with holdout predictions | Distinct holdout prediction vectors |",
                  "| --- | ---: | ---: |"])
    vectors = {gid: bytes(row["labels"]) for gid, row in predictions["graphs"].items() if "labels" in row}
    for arm, title in DIVERSITY_POLICIES.items():
        observed = [vectors[pair[arm]] for pair in pairs if pair[arm] in vectors]
        lines.append(f"| {title} | {len(observed)} | {len(set(observed))} |")

    lines.extend(["", "| Trial | Policy | Finished / shortlisted | Distinct reserve vectors | "
                  "CV disagreements | Reserve disagreements | Shared shortlist graphs | "
                  "Shortlist / confirmation elapsed / confirmation allowance (s) |",
                  "| ---: | --- | ---: | ---: | --- | --- | ---: | ---: |"])
    for trial, runs in enumerate(trial_runs, 1):
        old, new = (runs[arm]["confirmation"] for arm in arms)
        overlap = len(set(old["shortlist_graphs"]) & set(new["shortlist_graphs"]))
        for arm, stage in zip(arms, (old, new), strict=True):
            cv, reserve = (" / ".join(map(fmt, stage[key])) or "—" for key in ("cv_disagreements", "reserve_disagreements"))
            time = " / ".join(seconds(stage[key]) for key in ("shortlist_ns", "elapsed_ns", "allocated_ns"))
            lines.append(f"| {trial} | {DIVERSITY_POLICIES[arm]} | {stage['successful']} / {stage['shortlisted']} | "
                         f"{stage['distinct_predictions']} | {cv} | {reserve} | {overlap} | {time} |")


def write_work_totals(lines, trial_runs):
    lines.extend(["", "## Timed work accounting", "",
                  "Policy totals count the shared five Rust searches in both confirmation arms. Physical totals count "
                  "that work once. Elapsed time excludes scheduling and process cleanup.", "",
                  "| Scope | Search allowance (s) | Confirmation allowance (s) | Search elapsed (s) | "
                  "Confirmation and shortlist elapsed (s) | Completed search evaluations | Completed confirmations |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"])
    stages = [runs[arm]["confirmation"] for runs in trial_runs for arm in ("existing", "diversity")]
    confirmation_budget = seconds(len(stages)*30_000_000_000)
    confirmation_elapsed = seconds(sum(stage["shortlist_ns"] + stage["elapsed_ns"] for stage in stages))
    confirmed = sum(stage["successful"] for stage in stages)
    for scope, arms in (("Physical", ("existing", "rust", "golem")), ("Policy totals", DIVERSITY_POLICIES)):
        search_runs = [runs[arm] for runs in trial_runs for arm in arms]
        restarts = [row for run in search_runs for row in run["restarts"]]
        allocated, elapsed = (seconds(sum(row[key] for row in restarts)) for key in ("allocated_ns", "elapsed_ns"))
        completed = sum(run["counts"]["successful"] for run in search_runs)
        lines.append(f"| {scope} | {allocated} | {confirmation_budget} | {elapsed} | {confirmation_elapsed} | "
                     f"{completed} | {confirmed} |")


def write_gate_decisions(lines, trial_runs, pairs, predictions, starter):
    gate_runs = [runs["cv-gated"] for runs in trial_runs]
    gates = [run["gate"] for run in gate_runs]
    blocked = [gate for gate in gates if gate["blocked"]]
    to_starter = sum(gate["cv-gated"]["winner"]["graph_id"] == starter for gate in blocked)
    lines.extend(["", "### Gate decisions", "",
                  f"The gate blocked {len(blocked)} reserve winners, returning the starter in {to_starter} trials and "
                  f"an eligible alternative in {len(blocked)-to_starter}. "
                  f"There were {sum(gate['fallback'] for gate in gates)} shared fallbacks.",
                  "", "| Trial | Reserve-only graph | CV-gated graph | Blocked reserve winner | Starter selected | "
                  "Shared fallback | Same holdout predictions | Shortlist / confirmation elapsed / confirmation allowance (s) |",
                  "| ---: | --- | --- | --- | --- | --- | --- | ---: |"])
    vectors = {gid: row["labels"] for gid, row in predictions["graphs"].items() if "labels" in row}
    for trial, (run, gate, pair) in enumerate(zip(gate_runs, gates, pairs, strict=True), 1):
        chosen = [gate[arm]["winner"]["graph_id"] if gate[arm]["winner"] is not None else None for arm in GATE_POLICIES]
        old, new = chosen
        flags = ["yes" if flag else "no" for flag in (gate["blocked"], new == starter, gate["fallback"])]
        if all(gid in vectors for gid in pair.values()):
            same = "yes" if vectors[pair["reserve-only"]] == vectors[pair["cv-gated"]] else "no"
        else:
            same = "unavailable"
        elapsed = " / ".join(seconds(run["confirmation"][key]) for key in ("shortlist_ns", "elapsed_ns", "allocated_ns"))
        graphs = [f"`{gid}`" if gid is not None else "unavailable" for gid in (old, new)]
        lines.append(f"| {trial} | {' | '.join(graphs + flags)} | {same} | {elapsed} |")

    lines.extend(["", "<details>", "<summary>Challenger score differences from the starter</summary>", "",
                  "| Trial | Graph | CV F1 difference | Reserve F1 difference | Passes CV margin | Eligible |",
                  "| ---: | --- | ---: | ---: | --- | --- |"])
    for trial, gate in enumerate(gates, 1):
        for row in gate["candidates"]:
            cv, reserve = (fmt(row[key], delta=True) for key in ("cv_f1_delta", "reserve_f1_delta"))
            flags = ["yes" if row[key] else "no" for key in ("passes_cv_margin", "eligible")]
            lines.append(f"| {trial} | `{row['graph_id']}` | {cv} | {reserve} | {' | '.join(flags)} |")
    lines.extend(["", "</details>"])


def write_gate_work(lines, trial_runs):
    lines.extend(["", "## Timed work accounting", "",
                  "One physical search and confirmation served both rules in each paired trial. Policy attribution "
                  "charges the shared work to both rules. Elapsed time excludes scheduling and process cleanup.", "",
                  "| Scope | Search allowance (s) | Confirmation allowance (s) | Search elapsed (s) | "
                  "Shortlist and confirmation elapsed (s) | Admitted search evaluations | Completed search evaluations | "
                  "Confirmation admissions | Completed confirmations |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for scope, arms in (("Physical", ("reserve-only",)), ("Policy totals", GATE_POLICIES)):
        selected = [runs[arm] for runs in trial_runs for arm in arms]
        stages = [run["confirmation"] for run in selected]
        restarts = [restart for run in selected for restart in run["restarts"]]
        times = (sum(row["allocated_ns"] for row in restarts), len(stages)*ALLOWANCE_NS,
                 sum(row["elapsed_ns"] for row in restarts),
                 sum(row["shortlist_ns"] + row["elapsed_ns"] for row in stages))
        counts = [sum(row[key] for row in records) for records in ([run["counts"] for run in selected], stages)
                  for key in ("attempted", "successful")]
        lines.append(f"| {scope} | {' | '.join(map(seconds, times))} | {' | '.join(map(str, counts))} |")


def report_gate(selection, receipt, splits, scores, predictions):
    require(selection.get("cv_margin") == CV_MARGIN, "Frozen CV quality gate margin changed")
    lines = ["# FEDOT CV quality gate benchmark", "", f"Selection SHA-256 `{receipt}`.", "",
             f"Both policies used the same five 60-second searches and one 30-second confirmation. The CV margin was "
             f"{CV_MARGIN} weighted F1. Cells with two statistics show mean / median over valid trials. Paired "
             "effects use trials with both F1 scores available."]
    intervals, all_trials = {}, []
    for dataset, split in splits.items():
        frozen, heldout = selection["datasets"][dataset], scores[dataset]
        parts = split.manifest["splits"]
        lines.extend(["", f"## {split.manifest['dataset']}", "", f"{len(parts['development'])} search rows, "
                      f"{len(parts['confirmation'])} confirmation rows, and {len(parts['test'])} holdout rows."])
        starter = frozen["starter"]["graph_id"]
        trial_runs, pairs, trial_f1 = [], [], []
        graph_f1 = {gid: row.get("independent_test_f1") for gid, row in heldout["graphs"].items()}
        for trial in TRIALS:
            runs = {arm: frozen["runs"][f"{arm}-{trial}.json"] for arm in GATE_POLICIES}
            pair = {arm: run["winner"]["graph_id"] if run["valid_timing"] and run["winner"] is not None else None
                    for arm, run in runs.items()}
            trial_runs.append(runs)
            pairs.append(pair)
            trial_f1.append({arm: graph_f1.get(gid) for arm, gid in pair.items()})

        lines.extend(["", "### Mean and median per trial", "",
                      "| Policy | Valid trials | F1 available | Holdout F1 | Search admitted | Search completed | "
                      "Distinct search graphs | Distinct CV vectors | Finalist fits | Finalist scores | Distinct reserve vectors |",
                      "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
        for arm, title in GATE_POLICIES.items():
            eligible = [runs[arm] for runs in trial_runs if runs[arm]["valid_timing"]]
            f1 = [row[arm] for row in trial_f1 if row[arm] is not None]
            stats = [mean_median([run["counts"][key] for run in eligible]) for key in COVERAGE]
            stats.extend(mean_median([run["confirmation"][key] for run in eligible])
                         for key in ("root_fit_invocations", "successful", "distinct_predictions"))
            lines.append(f"| {title} | {len(eligible)} | {len(f1)} | {mean_median(f1)} | {' | '.join(stats)} |")
        lines.extend(["", f"Best starter holdout F1 is {fmt(graph_f1[starter])}."])
        write_trial_work(lines, trial_runs, trial_f1, heldout["groups"], policies=GATE_POLICIES)
        write_gate_decisions(lines, trial_runs, pairs, predictions[dataset], starter)
        intervals[dataset] = write_contrasts(lines, trial_f1, pairs, heldout, predictions[dataset], starter,
                                             primary=GATE_CONTRASTS, contrasts=GATE_CONTRASTS, family_size=2)
        for gid, row in heldout["graphs"].items():
            if error := row.get("error"):
                message = error["message"].replace("\n", " ")
                lines.append(f"- Held-out graph `{gid}` failed during {error['stage']} ({message}).")
        all_trials.extend(trial_runs)

    write_gate_work(lines, all_trials)
    gain = all(bounds.get(GATE_CONTRAST, (0, 0))[0] > 0 for bounds in intervals.values())
    decrease = all(bounds.get(GATE_CONTRAST, (0, 0))[1] < 0 for bounds in intervals.values())
    direction = "reliable gain" if gain else "reliable decrease" if decrease else "direction unestablished"
    lines.extend(["", "## Reliability decision", "",
                  "Bootstrap intervals use 10,000 shared paired-trial and whole-group draws with seed 104729. "
                  "Two-sided intervals use linear percentiles at 0.05 / (2 × 2) and its complement.", "",
                  f"- {GATE_CONTRAST} **{direction}** across both datasets."])
    return "\n".join(lines) + "\n"


def report(selection, receipt, splits, scores, predictions):
    if selection.get("suite_profile") == QUALITY_GATE_MODE:
        return report_gate(selection, receipt, splits, scores, predictions)
    diverse = selection.get("suite_profile") == DIVERSITY_MODE
    policies = DIVERSITY_POLICIES if diverse else POLICIES
    primary = DIVERSITY_PRIMARY if diverse else PRIMARY
    contrasts = DIVERSITY_CONTRASTS if diverse else CONTRASTS
    title = "FEDOT diversity-aware shortlisting benchmark" if diverse else "FEDOT finalist confirmation benchmark"
    lines = [f"# {title}", "", f"Selection SHA-256 `{receipt}`.", "",
             "Each policy received 330 seconds per trial. F1 is weighted on the 0–1 scale. Cells with two statistics "
             "show the mean followed by the median. Invalid timing remains in the terminal record and is excluded "
             "from summaries. A completed confirmation is one held-out development evaluation."]
    intervals, all_trials = {}, []
    for dataset, split in splits.items():
        frozen, heldout = selection["datasets"][dataset], scores[dataset]
        parts = split.manifest["splits"]
        lines.extend(["", f"## {split.manifest['dataset']}", "", f"{len(parts['development'])} search rows, "
                      f"{len(parts['confirmation'])} confirmation rows, and {len(parts['test'])} holdout rows."])
        starter = frozen["starter"]["graph_id"]
        trial_runs, trial_f1, pairs = [], [], []
        arms = (*policies, "provisional")
        graph_f1 = {gid: row.get("independent_test_f1") for gid, row in heldout["graphs"].items()}
        for trial in TRIALS:
            runs = {arm: frozen["runs"][f"{arm}-{trial}.json"] for arm in arms}
            pair = {arm: run["winner"]["graph_id"] if run["valid_timing"] and run["winner"] is not None else None
                    for arm, run in runs.items()}
            trial_runs.append(runs)
            pairs.append(pair)
            trial_f1.append({arm: graph_f1.get(gid) for arm, gid in pair.items()} | {"starter": graph_f1[starter]})
        if not diverse:
            comparable = [pair for pair in pairs if pair["confirmation"] is not None and pair["provisional"] is not None]
            changed = sum(pair["confirmation"] != pair["provisional"] for pair in comparable)
            lines.append(f"Confirmation chose a different graph from the provisional CV choice in {changed} of "
                         f"{len(comparable)} comparable trials.")
        write_summaries(lines, trial_runs, trial_f1, graph_f1[starter], policies=policies)
        write_trial_work(lines, trial_runs, trial_f1, heldout["groups"], policies=policies)
        if diverse:
            write_diversity(lines, trial_runs, pairs, predictions[dataset], starter)
            all_trials.extend(trial_runs)
        intervals[dataset] = write_contrasts(lines, trial_f1, pairs, heldout, predictions[dataset], starter,
                                             primary=primary, contrasts=contrasts, family_size=8 if diverse else 6)
        for gid, row in heldout["graphs"].items():
            if error := row.get("error"):
                message = error["message"].replace("\n", " ")
                lines.append(f"- Held-out graph `{gid}` failed during {error['stage']} ({message}).")

    if diverse:
        write_work_totals(lines, all_trials)
    lines.extend(["", "## Reliability decision", "",
                  "Bootstrap intervals use 10,000 shared paired-trial and group draws with seed 104729. Two-sided "
                  "intervals use linear percentiles at " + ("0.05 / (2 × 8) and its complement across eight" if diverse else
                                                           "0.05 / (2 × 6) and its complement across six") + " primary comparisons.", ""])
    for name in primary:
        gain = "unestablished"
        if all(intervals[key].get(name, (0, 0))[0] > 0 for key in splits):
            gain = "reliable gain"
        elif diverse and all(intervals[key].get(name, (0, 0))[1] < 0 for key in splits):
            gain = "reliable decrease"
        lines.append(f"- {name} **{gain}** across both datasets.")
    return "\n".join(lines) + "\n"


EXPOSURE = ("Available below margin", "Shortlisted below margin", "Scored below margin",
            "Beat starter below margin", "Reserve-only winner blocked")


def promotion_evidence(pair, starter):
    reserve, gated = pair["reserve-only"], pair["cv-gated"]
    shared = ("confirmation_sha256", "shortlist_sha256", "shortlist", "confirmation", "counts", "restarts", "valid_timing")
    require(all(reserve[key] == gated[key] for key in shared), "Both decisions must share one confirmation")
    gate, short = gated["gate"], gated["shortlist"]
    require(all(pair[arm]["winner"] == gate[arm]["winner"] for arm in GATE_POLICIES),
            "Report decisions differ from the shared gate replay")
    available = short["substitution"]["below_margin_available"]
    below = [row for row in gate["candidates"] if not row["passes_cv_margin"]]
    scored = any(row["id"] in gated["confirmation"]["scored_ids"] for row in below)
    starter_scored = 0 in gated["confirmation"]["scored_ids"]
    valid = gated["valid_timing"]
    beats_starter = valid and starter_scored and any(row["has_reserve_improvement"] for row in below)
    blocked = valid and starter_scored and gate["blocked"]
    choices = {arm: (run["winner"] or {}).get("graph_id") for arm, run in pair.items()}
    flags = (available, bool(below), scored, beats_starter, blocked)
    require(all(not later or earlier for earlier, later in zip(flags, flags[1:])),
            "Blocked-promotion evidence is inconsistent")
    matched_scores = valid and starter_scored and not gate["fallback"] and all(choices.values())
    values = {arm: -run["winner"]["fitness"] for arm, run in pair.items()} if matched_scores else {}
    status = ("invalid timing" if not valid else "unavailable" if not all(choices.values()) else
              "shared fallback" if gate["fallback"] else "blocked" if blocked else "unchanged")
    return {"exposure": flags, "values": values, "choices": choices, "status": status, "valid": valid,
            "fallback": gate["fallback"] and all(choices.values()), "unavailable": not matched_scores,
            "starter_scored": starter_scored, "substitution": short["substitution"],
            "blocked_to_starter": blocked and choices["cv-gated"] == starter}


def write_exposure(lines, trials):
    lines.extend(["", "| Step | Count / scheduled | Count / previous step |",
                  "| --- | ---: | ---: |"])
    previous = len(trials)
    for step, name in enumerate(EXPOSURE):
        count = sum(row["exposure"][step] for row in trials)
        ratio = f"{count} / {previous}" if previous else "unavailable"
        lines.append(f"| {name} | {count} / {len(trials)} | {ratio} |")
        previous = count
    counts = Counter(row["substitution"]["reason"] for row in trials)
    existing = sum(row["exposure"][1] and row["substitution"]["reason"] != "substituted" for row in trials)
    fallback = sum(row["fallback"] for row in trials)
    unavailable = sum(row["unavailable"] for row in trials)
    to_starter = sum(row["blocked_to_starter"] for row in trials)
    lines.extend(["", f"Substitutions completed in {counts['substituted']} trials. An existing below-margin "
                  f"finalist was retained in {existing}. Blocks returned the starter in {to_starter} trials "
                  f"and chose another challenger in {previous-to_starter}.",
                  f"Valid timing in {sum(row['valid'] for row in trials)} trials. "
                  f"The starter completed a reserve score in {sum(row['starter_scored'] for row in trials)}. "
                  f"Shared CV fallback supplied a graph in {fallback}. Reserve F1 was unavailable in "
                  f"{unavailable} paired comparisons."])


def report_blocked_promotions(selection, receipt):
    require(selection["cv_margin"] == CV_MARGIN, "Frozen CV margin changed")
    lines = ["# FEDOT blocked-promotions benchmark", "", f"Selection SHA-256 `{receipt}`.", "",
             "Both rules shared five 60-second searches, one ordered shortlist, and the same finalist fits "
             "at a 0.010 CV margin. The paired F1 statistics use the reserve scores used for selection. "
             "Both holdouts remain sealed."]
    all_pairs, all_trials = [], []
    for dataset in selection["datasets"].values():
        manifest, starter = dataset["inputs"], dataset["starter"]["graph_id"]
        pairs = [{arm: dataset["runs"][f"{arm}-{trial}.json"] for arm in GATE_POLICIES} for trial in TRIALS]
        trials = [promotion_evidence(pair, starter) for pair in pairs]
        all_pairs.extend(pairs)
        all_trials.extend(trials)
        lines.extend(["", f"## {manifest['dataset']}", ""])
        write_exposure(lines, trials)
        lines.extend(["", "| Policy | Starter choices | Scored pairs | Reserve F1 mean / median |",
                      "| --- | ---: | ---: | ---: |"])
        for arm, label in GATE_POLICIES.items():
            samples = [row["values"][arm] for row in trials if row["values"]]
            starter_count = sum(row["choices"][arm] == starter for row in trials)
            lines.append(f"| {label} | {starter_count} | {len(samples)} | {mean_median(samples)} |")
        paired = [row["values"]["cv-gated"] - row["values"]["reserve-only"] for row in trials if row["values"]]
        lines.append(f"| CV-gated minus reserve-only | — | {len(paired)} | {mean_median(paired, delta=True)} |")
        lines.extend(["", "| Trial | Original CV ranks | Final CV ranks | Substitution | Displaced | Added | "
                      "Reserve-only choice | CV-gated choice | Pair status | Paired reserve F1 |",
                      "| ---: | --- | --- | --- | --- | --- | --- | --- | --- | ---: |"])
        for trial, (pair, row) in enumerate(zip(pairs, trials, strict=True), 1):
            short = pair["cv-gated"]["shortlist"]
            original, final = (", ".join(str(item["cv_rank"]) for item in short[key] or ()) or "—"
                               for key in ("original_candidates", "candidates"))
            decision = row["substitution"]
            graphs = [f"`{gid}`" if gid else "—"
                      for gid in (decision["displaced"], decision["replacement"], *row["choices"].values())]
            diff = (row["values"]["cv-gated"] - row["values"]["reserve-only"]) if row["values"] else None
            action = decision["reason"].replace("_", " ")
            lines.append(f"| {trial} | {original} | {final} | {action} | {' | '.join(graphs)} | "
                         f"{row['status']} | {fmt(diff, delta=True)} |")
        lines.extend(["", "| Shared work per trial | Mean / median |", "| --- | ---: |"])
        for key, label in zip(COVERAGE, ("Search admissions", "Search completions", "Distinct graphs", "Distinct CV vectors"),
                              strict=True):
            lines.append(f"| {label} | {mean_median([pair['reserve-only']['counts'][key] for pair in pairs])} |")
        stages = [pair["reserve-only"]["confirmation"] for pair in pairs]
        for key, label in (("attempted", "Finalist admissions"), ("root_fit_invocations", "Confirmed finalist fits"),
                           ("successful", "Completed reserve scores")):
            lines.append(f"| {label} | {mean_median([stage[key] for stage in stages])} |")
    lines.extend(["", "## Suite totals"])
    write_exposure(lines, all_trials)
    write_gate_work(lines, all_pairs)
    fits = sum(pair["reserve-only"]["confirmation"]["root_fit_invocations"] for pair in all_pairs)
    lines.extend(["", f"Confirmed finalist root fits totaled {fits} physically and {2*fits} across policy attribution."])
    return "\n".join(lines) + "\n"


def report_cross_restart(selection, receipt):
    lines = ["# FEDOT cross-restart cache benchmark", "",
             f"Selection SHA-256 `{receipt}`.", "",
             "One paired 330-second trial per dataset. Both holdouts remain sealed.", ""]
    totals = {arm: [] for arm in CROSS_RESTART_ARMS}
    pairs = []
    for dataset in selection["datasets"].values():
        lines += [f"## {dataset['inputs']['dataset']}", "",
                  "| Policy | Admitted | Completed | Cache hits | Fresh completions | Failed | Incomplete | Late | Search root fits | Unknown root fits | Search node fits | Distinct graphs | Distinct CV vectors | Search elapsed (s) | Confirmation elapsed (s) | Finalist fits |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
        rows = [dataset["runs"][f"{arm}-1.json"] for arm in CROSS_RESTART_ARMS]
        names = ("Current Rust", "Rust with cache")
        for name, row in zip(names, rows, strict=True):
            counts, stage = row["counts"], row["confirmation"]
            values = [counts[field] for field in (
                "attempted", "successful", "cache_hits", "fresh_successful", "failed", "incomplete", "late",
                "root_fit_invocations", "unknown_root_fits", "node_fits", "distinct_graphs", "distinct_predictions",
            )]
            values += [f"{sum(w['elapsed_ns'] for w in row['restarts']) / 1e9:.3f}",
                       f"{(stage['shortlist_ns'] + stage['elapsed_ns']) / 1e9:.3f}", stage["root_fit_invocations"]]
            lines.append("| " + " | ".join(map(str, (name, *values))) + " |")
        lines += ["", "| Policy | Winner reserve F1 | Best starter reserve F1 | Gain over starter |",
                  "| --- | ---: | ---: | ---: |"]
        dataset_scores = []
        for arm, name, row in zip(CROSS_RESTART_ARMS, names, rows, strict=True):
            winner, starter, stage = row["winner"], row["reserve_starter"], row["confirmation"]
            score = -winner["fitness"] if row["valid_timing"] and winner and starter is not None and not stage["fallback"] else None
            gain = None if score is None else score + starter
            dataset_scores.append(score)
            if gain is not None:
                totals[arm].append((score, gain))
            lines.append(f"| {name} | {fmt(score)} | {fmt(-starter if starter is not None else None)} | {fmt(gain, delta=True)} |")
        if all(score is not None for score in dataset_scores):
            delta = dataset_scores[1] - dataset_scores[0]
            pairs.append(delta)
            lines += ["", f"Cached minus current reserve F1 {fmt(delta, delta=True)}."]
        lines.append("")
    lines += ["## Across datasets", "", "| Policy | Reserve F1 mean / median | Gain over starter mean / median | Starter wins / scored |",
              "| --- | ---: | ---: | ---: |"]
    for arm, name in zip(CROSS_RESTART_ARMS, ("Current Rust", "Rust with cache"), strict=True):
        scores, gains = [r[0] for r in totals[arm]], [r[1] for r in totals[arm]]
        lines.append(f"| {name} | {mean_median(scores)} | {mean_median(gains, delta=True)} | {sum(g > 0 for g in gains)} / {len(gains)} |")
    lines += ["", f"Paired cached minus current reserve F1 mean / median {mean_median(pairs, delta=True)}.",
              "", "Reserve scores were used in winner selection.", ""]
    return "\n".join(lines)


def compare(args, selection, receipt, splits):
    output = args.suite / "comparison.md"
    if selection.get("suite_profile") == BLOCKED_PROMOTIONS_MODE:
        content = report_blocked_promotions(selection, receipt)
    elif selection.get("suite_profile") == CROSS_RESTART_MODE:
        content = report_cross_restart(selection, receipt)
    else:
        scores, predictions = verified_scores(args.suite, selection, receipt, splits)
        content = report(selection, receipt, splits, scores, predictions)
    output.write_text(content, encoding="utf-8")
    print(output)
