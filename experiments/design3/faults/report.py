#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Reconstruct every verdict and generate or verify the portable receipts."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import tempfile

from audit import compare_result, load_raw, signal
from campaign import recipe, save
from inventory import A, D2, HERE, TOTALS, require, sha, snapshot
from silent import RESET, UNUSED
from targeted import suite as targeted_cases
from vectors import generate


def proof_labels():
    return {"core-sample": 16, **{f"sm{i}-{name}": count for i in range(4)
                                  for name, count in (("valid", 1), ("payload", 34))}}


def proof_check(record, cells, edits):
    require(record["source"] == D2 and record["cells"] is cells, "wrong proof configuration")
    require(record["harness"] == sha((HERE / "silent.py").read_bytes()), "different proof script")
    contexts = proof_labels()
    require(set(record["checks"]) == set(contexts), "incomplete state comparisons")
    for tag, width in contexts.items():
        result = record["checks"][tag]
        require(result["private"] == width and result["shared"] > 0 and
                result["free_undefined"] >= 0 and result["sat_pass"] == 1 and
                result["negative_controls"] == 2, f"bad proof at {tag}")
    required = sorted([*RESET, *UNUSED])
    require(set(record["edits"]) == set(map(str, required)), "unexpected structural comparisons")
    for index in required:
        result = record["edits"][str(index)]
        difference = [] if index in UNUSED else [RESET[index][0]] * (1 if index == 27 else 4)
        require(result["mutant_sha256"] == edits[index].digest and
                result["reset_differences"] == difference, f"wrong structural check at {index}")


def proof_raw(folder):
    text = (folder / "proof.log").read_text()
    steps = re.findall(r"^=== (\w+) exit=(\S+) wall=[\d.]+ s$", text, re.M)
    sequence = ["elaborate", *(tag.split("-")[1] for tag in proof_labels()),
                *(["elaborate"] * (len(RESET) + len(UNUSED)))]
    require(steps == [(task, "0") for task in sequence] and "ERROR:" not in text,
            f"missing or failed proof stages at {folder}")
    labels = ("model found: FAIL!", "model found: FAIL!", "no model found: SUCCESS!")
    expected = [(tag.split("-")[1], outcome) for tag in proof_labels() for outcome in labels]
    markers = re.findall(r"^D3SAT (\w+) SAT proof finished - (.+)$", text, re.M)
    require(markers == expected, f"missing solver proof or control at {folder}")
    return json.loads((folder / "proof.json").read_bytes())


def suites(root, edits, tmp):
    rows, digest = generate(root, tmp / "primary.hex")
    yield "run", edits, rows, recipe(root, digest, len(rows))
    yield "targeted", *targeted_cases(root, edits, tmp / "targeted.hex")


def gather(raw, gen, suite_data):
    result = {"schema": 1, "suites": {}, "proofs": {}}
    for name, chosen, rows, spec in suite_data:
        records, total = load_raw(raw / name, gen, chosen, rows, spec)
        print(name, len(records) - 1, "edits plus control", round(total, 1), "seconds")
        guards = {}
        for index, record in records.items():
            if record["verdict"] != "build":
                continue
            log = (raw / name / ("%03d.log" % index)).read_text()
            errors = re.findall("^ERROR: .+$", log, re.M)
            require(errors, f"missing build termination at {index}")
            guards[str(index)] = errors[-1]
        result["suites"][name] = {"recipe": spec, "records": list(records.values()),
                                  "terminations": guards}
    for name in ("silent", "silent-cells"):
        result["proofs"][name] = proof_raw(raw / name)
    return result


def assess(data, gen, edits, suite_data):
    require(data["schema"] == 1, "unsupported receipts")
    require(set(data["suites"]) == {name for name, *_ in suite_data}, "wrong suites")
    require(set(data["proofs"]) == {"silent", "silent-cells"}, "missing proof configuration")
    for name, proof in data["proofs"].items():
        proof_check(proof, name == "silent-cells", edits)
    decisions = {}
    for name, chosen, rows, spec in suite_data:
        supplied = data["suites"][name]
        require(supplied["recipe"] == spec and chosen[0].index == 0, f"wrong recipe for {name}")
        rejected = supplied["terminations"]
        ids = set()
        for edit, row in zip(chosen, supplied["records"], strict=True):
            compare_result(edit, row, gen, rows)
            n = edit.index
            if not n:
                continue
            previous = decisions.get(n)
            if name == "run":
                require(previous is None, f"duplicate primary verdict {n}")
            else:
                require(previous and previous[0] == "open", f"already settled edit {n}")
            if row["verdict"] == "build":
                ids.add(str(n))
                termination = rejected[str(n)]
                if "has no driver" in row["reason"]:
                    require(re.fullmatch(r"ERROR: Found 28 problems.*", termination), "missing undriven wires")
                elif row["stage"] == "loops":
                    require(termination == "ERROR: Compilation failed", "wrong Slang termination")
                else:
                    require(termination == row["reason"], "wrong Yosys termination")
            decisions[n] = (row["verdict"], name, row)
        require(set(rejected) == ids, "unexpected build rejection")
    require(set(decisions) == set(range(1, len(edits))), "incomplete census")
    for n in sorted([*RESET, *UNUSED]):
        verdict, name, row = decisions[n]
        require(verdict == "open" and row["reason"] == "no difference", f"proof conflicts at {n}")
        decisions[n] = ("equivalent", "both proofs", row)
    return decisions


def detail(result):
    verdict, suite, row = result
    if verdict == "equivalent":
        n = row["index"]
        if n in UNUSED:
            return "Unused mask, identical netlists"
        return f"Reset of {RESET[n][0]}, guarded comparison"
    if verdict == "caught":
        prefix = "" if suite == "run" else suite + " "
        return (f"{prefix}{row['case']} clock {row['cycle']}, {signal(row)}, "
                f"{row['want']} to {row['got']}")
    if verdict == "build" and row["index"] == 28:
        return "28 undriven output_modes bits"
    return row["reason"]


def code(value):
    return chr(96) + value.replace("|", r"\|") + chr(96)


def render(decisions, edits):
    lines = ["# D2 single-edit results", "",
             "Rebuild from [the receipts](evidence.json) using [report.py](report.py).",
             "The [method](README.md) explains the clock numbers, reproduction commands",
             "and proof limits. All register addresses and word pairs are hexadecimal.",
             "Each pair gives the expected value followed by the edited chip's result.",
             "", f"Candidate-A source tree {code(A)}", "", f"D2 source tree {code(D2)}", "",
             "| File | Caught | Build rejected | Equivalent | Open | Total |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for file in [*TOTALS, "Total"]:
        counts = Counter(decisions[e.index][0] for e in edits[1:] if file in ("Total", e.name))
        numbers = [counts[k] for k in ("caught", "build", "equivalent", "open")]
        lines.append("| " + file + " | " + " | ".join(map(str, [*numbers, sum(numbers)])) + " |")
    lines.extend(["", "| No. | Single change | Verdict | Evidence |", "| ---: | --- | --- | --- |"])
    for e in edits[1:]:
        item = decisions[e.index]
        lines.append(f"| {e.index} | {code(e.label)} | {item[0]} | {code(detail(item))} |")
    return "\n".join(lines) + "\n"


def main(raw, folder, create):
    with snapshot() as (root, gen, edits), tempfile.TemporaryDirectory() as tmp:
        suite_data = list(suites(root, edits, Path(tmp)))
        evidence = folder / "evidence.json"
        summary = folder / "results.md"
        if raw:
            data = gather(raw, gen, suite_data)
        else:
            data = json.loads(evidence.read_bytes())
        decisions = assess(data, gen, edits, suite_data)
        table = render(decisions, edits)
        if create:
            folder.mkdir(exist_ok=False, parents=True)
            save(evidence, data)
            summary.write_text(table)
        else:
            require(data == json.loads(evidence.read_bytes()), "receipts differ from raw records")
            require(table == summary.read_text(), "stale report")
        print(len(decisions), "edits", dict(Counter(result[0] for result in decisions.values())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, help="directory with fresh campaigns and proofs")
    parser.add_argument("--output", type=Path, help="new destination for receipts, requires --raw")
    parser.add_argument("--check", type=Path, default=HERE, help="existing receipts to verify")
    args = parser.parse_args()
    if args.output and not args.raw:
        parser.error("--output requires --raw")
    main(args.raw, args.output or args.check, args.output is not None)
