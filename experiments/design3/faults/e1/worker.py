#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Run the E1 campaign in one process, stopping on any invalid control or record."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from source import BASE, C2, E1, GENERATOR, TREE, require, sha, snapshot
from observations import CAPTURES, PICO, PROBES, generate
from audit import audit_log, compare_result
from campaign import run_one, save


def family(edit):
    if not edit.index:
        return "control"
    if edit.name != "mimic_sm.v":
        return "registers"
    n = edit.line
    if n in (224, 407, 418, 419, 420, 561, 569, 789, 792):
        return "IRQ WAIT"
    if n in (234, 509):
        return "FIFO"
    if n in (548, 668, 669, 670):
        return "MOV"
    if n in (790, 794, 795, 796, 797, 904, 905):
        return "EXEC"
    if n in (767, 897):
        return "watchdog"
    return "other issue logic"


def priority(edits):
    groups = {}
    names = ("IRQ WAIT", "FIFO", "MOV", "EXEC", "registers", "watchdog", "other issue logic")
    for name in names:
        groups[name] = [e.index for e in edits[1:] if family(e) == name]
    ids = []
    for sections in (names[:4], names[4:]):
        for pos in range(max(len(groups[g]) for g in sections)):
            ids.extend(groups[g][pos] for g in sections if pos < len(groups[g]))
    require(sorted(ids) == list(range(1, len(edits))), "incomplete priority order")
    return ids


def recipe(root, rows, vectors, anchors):
    shared = ("inventory.py", "vectors.py", "compare.sv", "campaign.py", "audit.py")
    own = ("e1/source.py", "e1/observations.py", "e1/worker.py")
    return {
        "source": E1, "base": C2, "tree": TREE, "generator": sha((root / GENERATOR).read_bytes()),
        "harness": {p: sha((BASE / p).read_bytes()) for p in shared + own},
        "probes": {p: sha((PICO / p).read_bytes()) for p in PROBES}, "captures": CAPTURES,
        "cycles": len(rows), "vectors": sha(vectors),
        "anchors": sha(json.dumps(anchors, sort_keys=True).encode()),
    }


def tools():
    versions = {}
    for tool in ("iverilog", "vvp", "yosys"):
        msg = subprocess.run([tool, "-V"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             check=True, text=True).stdout
        versions[tool] = msg.strip().splitlines()[0]
    return versions


def checked(e, row, log, gen, rows):
    compare_result(e, row, gen, rows)
    return audit_log(e, row, log.read_text(), gen, rows)


def worker(out, ids, resume=False, control=False):
    if hasattr(os, "sched_setaffinity"):
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    print("PID", os.getpid(), "start", time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()),
          "UTC", flush=True)
    require(not (ids and control), "a control-only run accepts no edit IDs")
    out.mkdir(parents=True, exist_ok=resume)
    os.environ["TMPDIR"] = tempfile.tempdir = str(out)
    with snapshot() as (root, gen, edits, lines):
        ids = [] if control else ids or priority(edits)
        require(len(set(ids)) == len(ids) and set(ids) <= set(range(1, len(edits))), "bad IDs")
        rows, vectors, anchors = generate(root)
        spec = recipe(root, rows, vectors, anchors)
        data = {"recipe.json": spec, "tools.json": tools(), "anchors.json": anchors}
        if (out / "recipe.json").exists():
            for file, obj in data.items():
                require(json.loads((out / file).read_bytes()) == json.loads(json.dumps(obj)),
                        "cannot resume with changed " + file)
            require((out / "stimulus.hex").read_bytes() == vectors, "changed vectors")
        else:
            require(not any(out.glob("[0-9]*.*")), "missing recipe")
            (out / "stimulus.hex").write_bytes(vectors)
            for file, obj in reversed(data.items()):
                save(out / file, obj)
        print("E1", spec["vectors"], len(rows), "clocks", flush=True)
        for index in (0, *ids):
            e = edits[index]
            fn, log = out / f"{index:03d}.json", out / f"{index:03d}.log"
            if resume and fn.exists():
                checked(e, json.loads(fn.read_bytes()), log, gen, rows)
                continue
            if log.exists():
                log.rename(out / f"{index:03d}.{time.time_ns()}.interrupted.log")
            print(index, e.label, flush=True)
            row = run_one(out, root, gen, e, rows)
            if not index:
                require((row["verdict"], row.get("reason")) == ("open", "no difference"),
                        f"failed control {row} in {log}")
                row["verdict"] = "clean"
            wall = checked(e, row, log, gen, rows)
            save(fn, row)
            print(index, row["verdict"], row.get("case", row.get("reason")),
                  row.get("cycle", ""), "wall %.3f" % wall, flush=True)
        totals = Counter(json.loads(p.read_bytes())["verdict"]
                         for p in sorted(out.glob("[0-9][0-9][0-9].json")))
        print("totals", dict(totals), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("ids", type=int, nargs="*")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--control-only", action="store_true")
    args = parser.parse_args()
    worker(args.output.resolve(), args.ids, args.resume, args.control_only)
