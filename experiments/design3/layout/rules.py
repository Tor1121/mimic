# SPDX-License-Identifier: Apache-2.0
"""Bind Magic completion to the saved GDS. Repeat a missing log as a separate check."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shutil

from restore import digest, load, require
from reserve.completion import count

FIELD = "magic__drc_error__count"


def boxes(report):
    """Return every marker with its rule, retaining duplicates, in any order."""
    lines = report.splitlines()
    markers = Counter()
    rule = None
    for i, line in enumerate(lines):
        label = line.strip()
        if not label or label.startswith("[") or set(label) == {"-"}:
            continue
        if re.fullmatch(r"(?:-?\d+(?:\.\d+)?um\s+){3}-?\d+(?:\.\d+)?um", label):
            require(rule is not None, "Box without a rule")
            markers[(rule, *label.split())] += 1
        elif i+1 < len(lines) and set(lines[i+1].strip()) == {"-"}:
            rule = label
        else:
            raise ValueError(f"Unrecognised rule report line {line!r}")
    n, = re.findall(r"^\[INFO\] COUNT: (\d+)$", report, re.M)
    require(markers.total() == int(n) > 0, "Unexpected number of boxes")
    return markers


def product(work):
    run = work/"chip/runs/wokwi"
    record = load(work/"evidence/verified.json")
    views = {}
    for key in ("gds", "def"):
        file, = (run/"final"/key).iterdir()
        require(digest(file) == record["verified_sha256"][key], f"Altered {key}")
        views[key] = file
    return run, views


def inspect(work, output):
    run, views = product(work)
    target, = run.glob("*-magic-drc")
    incoming = load(target/"state_in.json")
    require(load(run/"resolved.json")["MAGIC_DRC_USE_GDS"] is True, "Expected stream DRC")
    require(Path(incoming["gds"]).name == views["gds"].name, "Unexpected original GDS")
    saved = target/"reports/drc.magic.rpt"
    original = saved.read_text()
    step_count = load(target/"state_out.json")["metrics"][FIELD]
    final_count = load(run/"final/metrics.json")[FIELD]
    require(step_count == final_count == boxes(original).total(), "Archived DRC mismatch")
    # For the first jobs we kept the raw markers and counts but not the
    # standalone completion log. Repeat on precisely this stream, with
    # no copied metrics. Never report a repeated log as the original.
    repeated = not (target/"magic-drc.log").is_file()
    if repeated:
        again, = (work/"chip/runs/rules").glob("*-magic-drc")
        initial = load(again/"state_in.json")
        require(initial["metrics"] == {}, "Inherited counters")
        for key, file in views.items():
            require(Path(initial[key]) == file and digest(Path(initial[key])) == digest(file),
                    "Recheck did not use the verified file")
        require(load(again/"state_out.json")["metrics"][FIELD] == step_count, "New DRC count")
        require(load(work/"chip/runs/rules/resolved.json")["MAGIC_DRC_USE_GDS"] is True, "Not GDS")
        target = again
    logs, report = target/"magic-drc.log", target/"reports/drc.magic.rpt"
    contents = report.read_text()
    n = count(logs.read_text(), contents, step_count, final_count)
    require(boxes(contents) == boxes(original), "DRC rule or box changed")
    for f in (logs, report):
        shutil.copyfile(f, output/f.name)
    return dict(boxes=n, repeated=repeated, def_sha256=digest(views["def"]), gds_sha256=digest(views["gds"]),
                log_sha256=digest(logs), report_sha256=digest(report), original_report_sha256=digest(saved))


def prepare(work):
    run, views = product(work)
    old, = run.glob("*-magic-drc")
    if (old/"magic-drc.log").is_file():
        return "original"
    require(not (work/"chip/runs/rules").exists(), "Use a new work directory")
    state = dict(metrics={}, **{k: str(v) for k,v in views.items()})
    with (work/"chip/rules-in.json").open("x") as f:
        json.dump(state, f, indent=2)
    return "repeat"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("inspect", "prepare"))
    p.add_argument("work", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    w = a.work.resolve()
    if a.action == "prepare":
        print(prepare(w))
    else:
        print(json.dumps(inspect(w, a.out.resolve()), indent=2))
