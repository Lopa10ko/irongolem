"""Count accepted edits on identical, temporary 022 and 023 Rust test copies.

Run python3 instrument.py from this directory. The same three Rust regression
cases must preserve the 022 ordered traces and event counts. Reverse-index
conversions are recorded separately because the storage implementation differs.
No evaluator is changed. No timing is collected.
"""
import json
from pathlib import Path
import subprocess
import tempfile

from restore import HERE, revert, snapshot


def inject(path, marker, replacement):
    text = path.read_text()
    if text.count(marker) != 1:
        raise ValueError(f"Expected one {marker!r} in {path}")
    path.write_text(text.replace(marker, replacement))


def instrument(root):
    src = root / "crates/irongolem/src/golem"
    ops = src / "optimisers/genetic/operators"
    profile = src / "optimisers/profile.rs"
    inject(profile, "pub struct Timings {", "pub struct Timings {\n    pub variation: Variation,")
    with profile.open("a") as out:
        out.write((HERE / "events.rs").read_text())

    def count(path, marker, counter):
        inject(path, marker, f"crate::golem::optimisers::profile::observe(|v| v.{counter} += 1);\n{marker}")

    mutation = ops / "mutation.rs"
    count(mutation, "let indexed = if mutation_type", "mutation_attempts")
    count(mutation, "continue;", "rejected_mutations")
    count(mutation, "return None;\n            }\n            let op =", "unchanged_mutations")
    marker = "let op = crate::golem::optimisers::history::ParentOperator::new("
    inject(mutation, marker, """crate::golem::optimisers::profile::observe(|v| match mutation_type {
        MutationTypesEnum::SingleAdd => v.insertions += 1,
        MutationTypesEnum::SingleDrop => v.deletions += 1,
        MutationTypesEnum::SingleEdge => v.edges += 1,
        _ => v.other_mutations += 1,
    });
    """ + marker)
    cross = ops / "crossover.rs"
    count(cross, "return None;\n        }\n\n        let crossover_func", "skipped_pairs")
    count(cross, "let mut first_object = ind_first", "crossover_attempts")
    count(cross, "continue;\n            }\n\n            let are_correct", "unchanged_pairs")
    count(cross, "let op_type = format!", "accepted_pairs")
    marker = "return Some((first, second));\n            }"
    inject(cross, marker, marker + "\ncrate::golem::optimisers::profile::observe(|v| v.rejected_pairs += 1);")
    count(src / "dag/linked_graph/children.rs", "let mut map = HashMap::with_capacity(edges.len());",
          "map_conversions")


def observe(root):
    instrument(root)
    test = root / "irongolem-tests/tests/unit/optimizers/gp_operators/structural_variation.rs"
    marker = "let front = opt.optimise_batched(&mut eval).unwrap();"
    inject(test, marker, """use irongolem::golem::optimisers::profile;
        profile::take();
        """ + marker + """
        println!("EVENTS {}", serde_json::to_string(&profile::take().variation).unwrap());""")
    cmd = ["cargo", "test", "--locked", "--release", "--features", "irongolem/search-profile",
           "-p", "irongolem-tests", "--test", "unit", "structural_search_preserves", "--",
           "--test-threads=1", "--nocapture"]
    result = subprocess.run(cmd, cwd=root, stdout=subprocess.PIPE, text=True, check=True)
    records = [json.loads(line.split("EVENTS ", 1)[1]) for line in result.stdout.splitlines()
               if "EVENTS " in line]
    return dict(zip(("mutation", "crossover", "mixed"), records, strict=True))


def check(rows):
    for name in ("mutation", "crossover", "mixed"):
        old, new = (rows[arm][name].copy() for arm in ("022", "023"))
        old.pop("map_conversions")
        new.pop("map_conversions")
        if old != new or new["other_mutations"]:
            raise ValueError(f"Different operator work in {name}")
        accepted = [new[k] for k in ("insertions", "deletions", "edges")]
        if (min(accepted) > 0) != (name != "crossover") or (name == "crossover" and sum(accepted)):
            raise ValueError(f"Unexpected mutation coverage in {name}")
        if (new["accepted_pairs"] > 0) != (name != "mutation"):
            raise ValueError(f"Unexpected crossover coverage in {name}")
        if new["mutation_attempts"] != sum(accepted) + new["unchanged_mutations"] + new["rejected_mutations"]:
            raise ValueError("Unaccounted mutation")
        if new["crossover_attempts"] != sum(new[k] for k in ("accepted_pairs", "rejected_pairs", "unchanged_pairs")):
            raise ValueError("Unaccounted crossover")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        reports = {}
        for arm in ("022", "023"):
            root = Path(work) / arm
            expected = snapshot(root)
            if arm == "022":
                revert(root, expected)
            ref = Path("specs/014-native-multi-objective/data/reference.json")
            (root/ref).parent.mkdir(parents=True, exist_ok=True)
            (root/ref).write_bytes((HERE.parents[1]/ref).read_bytes())
            reports[arm] = observe(root)
        check(reports)
        print(json.dumps(reports, indent=2))
