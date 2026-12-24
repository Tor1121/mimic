#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Audit the primary simulation and synthesis receipts against their raw logs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import tempfile

from campaign import build_commands, diagnostics, recipe, simulation
from inventory import require, sha, snapshot
from vectors import generate


def checks(gen, edit):
    return [task for task, command in build_commands(gen, edit)] + ["compile"]


def signal(row):
    if row.get("channel") == "read":
        return "read %02x" % ((int(row["row"], 16) >> 113) & 127)
    return row.get("channel", "")


def compare_result(edit, row, gen, rows):
    """Check a stored receipt without needing the original simulator or logs."""
    n, verdict = edit.index, row["verdict"]
    for key, value in (("index", n), ("edit", edit.label), ("mutant_sha256", edit.digest)):
        require(row[key] == value, f"identity mismatch for {n}, {key}")
    tasks = checks(gen, edit)
    ran = row["passed"]
    require(ran == tasks[:len(ran)], f"unexpected checks for {n}")
    require((verdict == "clean") == (not n), f"wrong control for {n}")
    if verdict == "build":
        require(len(ran) < len(tasks) and tasks[len(ran)] == row["stage"], f"missing build at {n}")
        # The separate raw-log check also requires a fatal process diagnostic
        # after the undriven wire warning.
        diagnostic = row["reason"]
        if "has no driver" in diagnostic:
            require(n == 28 and row["stage"] == "process-top" and "output_modes" in diagnostic,
                    f"bad driver warning at {n}")
        else:
            require(diagnostics(row["stage"], diagnostic) == row["reason"], f"bad diagnostic at {n}")
    elif verdict == "caught":
        require(ran == tasks, f"incomplete compile for {n}")
        line = "FATAL: compare.sv:1: D3MISS {cycle} {channel} {want} {got}\n".format(**row)
        decision = simulation(1, line, rows)
        require(decision["verdict"] == "caught" and decision.items() <= row.items(),
                f"mismatched witness {n}")
        width = {"read": 32, "levels": 16, "directions": 8, "fifo": 8, "irq": 1}[row["channel"]]
        require(int(row["got"], 16) < (1 << width), f"out-of-range observation at {n}")
    elif verdict == "open":
        require(row.get("reason"), f"missing explanation {n}")
        if row["reason"] == "no difference":
            require(ran == tasks, f"missing compile {n}")
    elif verdict == "clean":
        require(ran == tasks and row["reason"] == "no difference", "invalid control")
    else:
        raise ValueError(f"unknown verdict at {n}")


def audit_log(edit, row, text, gen, rows):
    """Require complete build/compile ordering and the primary assertion."""
    lines = text.splitlines()
    require(lines[:2] == [edit.label, edit.digest], f"wrong source in log {edit.index}")
    headers = list(re.finditer(r"^=== ([\w-]+) exit=(None|-?\d+) wall=([\d.]+) s\n", text, re.M))
    builds = dict(build_commands(gen, edit))
    steps, seconds = [], 0.0
    for index, header in enumerate(headers):
        task, code, duration = header.groups()
        end = headers[index + 1].start() if index + 1 < len(headers) else len(text)
        command, _, body = text[header.end():end].partition("\n")
        require(command.split()[0] == {"compile": "iverilog", "simulate": "vvp"}.get(task, "yosys"),
                f"wrong command at {edit.index} {task}")
        if task == "compile":
            prefix = f"iverilog -g2012 -I. -DCYCLES={len(rows)} -s compare -o run.vvp "
            require(command.startswith(prefix) and command.endswith("compare.sv " + " ".join(gen.CORE)),
                    f"wrong files at {edit.index}")
        elif task == "simulate":
            require(command == "vvp -n run.vvp", "unexpected simulator command")
        else:
            require(command == " ".join(builds[task]), f"wrong command at {edit.index} {task}")
        if code == "0":
            require("ERROR:" not in body and "FATAL:" not in body,
                    f"diagnostic on successful step at {edit.index} {task}")
        steps.append((task, int(code) if code != "None" else None, body))
        seconds += float(duration)
    require(steps and all(code == 0 for _, code, _ in steps[:-1]), f"earlier failure at {edit.index}")
    require([t for t, _, _ in steps[:-1]] == row["passed"], f"incomplete log at {edit.index}")
    task, code, body = steps[-1]
    if task == "simulate":
        result = simulation(code, body, rows)
        if result["verdict"] == "caught":
            require(body.count("FATAL:") == 1 and "D3UNKNOWN" not in body, "ambiguous assertion")
        if not edit.index:
            require(code == 0 and result.get("reason") == "no difference", "control did not pass")
            result["verdict"] = "clean"
        require(result.items() <= row.items(), f"simulation discrepancy at {edit.index}")
    else:
        require(task == row["stage"], f"wrong build stage at {edit.index}")
        if row["verdict"] == "build":
            require(code and code > 0 and diagnostics(task, body) == row["reason"],
                    f"missing compile diagnostic {edit.index}")
        else:
            require(row["verdict"] == "open", "only an explicit build diagnostic can end a build")
    return seconds


def load_raw(folder, gen, edits, rows, spec, partial=False):
    require(spec == json.loads((folder / "recipe.json").read_bytes()), "different harness")
    require(sha((folder / "stimulus.hex").read_bytes()) == spec["vectors"], "different inputs")
    records, total = {}, 0
    for e in edits:
        path = folder / ("%03d.json" % e.index)
        if e.index and partial and not path.exists():
            continue
        row = json.loads(path.read_bytes())
        compare_result(e, row, gen, rows)
        total += audit_log(e, row, path.with_suffix(".log").read_text(), gen, rows)
        records[e.index] = row
    return records, total


def read(folder, partial=False):
    with snapshot() as (root, gen, edits):
        with tempfile.TemporaryDirectory() as td:
            rows, digest = generate(root, Path(td) / "stimulus.hex")
        identity = recipe(root, digest, len(rows))
        records, total = load_raw(folder, gen, edits, rows, identity, partial)
        print(f"{len(records) - 1}/{len(edits) - 1} edits, {total:.1f} s recorded including controls")
        print(dict(Counter(row["verdict"] for row in records.values())))
        for n, row in records.items():
            if row["verdict"] in ("open", "build"):
                print(n, row["verdict"], row["reason"])
        return identity, records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--partial", action="store_true", help="check only the rows present")
    args = parser.parse_args()
    read(args.folder, args.partial)
