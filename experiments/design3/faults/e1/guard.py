#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Test the mode-switch precondition. Keep this diagnostic out of the detection count."""
import argparse
import os
from pathlib import Path
import tempfile

from source import HERE, require, sha, snapshot
from worker import checked, recipe, tools
from campaign import run_one, save
from observations import Checks, MEASURED
from invariant import INDEX


def stimuli(root, edits):
    s = Checks(root)
    for restart in (True, False):
        name = "restart-before-switch" if restart else "unsupported-switch"
        s.begin(name, 0, 0xc020, 0xe035, 2)
        s.write(0, 0x101)
        s.edge()                      # legacy IRQ WAIT 0, PC still 0
        s.read(4, 1)
        s.read(0x23, 0)
        s.write(0, 0)
        if restart:
            s.write(0, 0x10)          # clear the old phase before changing modes
        s.write(0x6a, MEASURED)
        s.write(0, 0x101)
        s.ticks(3)
        s.read(0x23, int(restart))    # only the unsupported sequence can use stale state
        s.read(4, 1)
        s.read(0x29, 0)
    vectors = "".join(r.hex() for r in s.rows).encode()
    anchors = {"captured": {}, "literal_reads": s.literals}
    spec = recipe(root, s.rows, vectors, anchors)
    spec["harness"]["e1/guard.py"] = sha((HERE / "guard.py").read_bytes())
    return [edits[0], edits[INDEX]], s.rows, spec, anchors, vectors


def run(out):
    if hasattr(os, "sched_setaffinity"):
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    os.environ["OMP_NUM_THREADS"] = "1"
    out.mkdir(exist_ok=False, parents=True)
    os.environ["TMPDIR"] = tempfile.tempdir = str(out)
    with snapshot() as (root, gen, edits, _):
        selected, rows, spec, anchors, vectors = stimuli(root, edits)
        (out / "stimulus.hex").write_bytes(vectors)
        for name, data in (("recipe", spec), ("tools", tools()), ("anchors", anchors)):
            save(out / (name + ".json"), data)
        for edit in selected:
            print(edit.index, edit.label, flush=True)
            record = run_one(out, root, gen, edit, rows)
            if not edit.index:
                require(record["verdict"] == "open" and record["reason"] == "no difference",
                        f"guard control failed {record}")
                record["verdict"] = "clean"
            checked(edit, record, out / f"{edit.index:03d}.log", gen, rows)
            save(out / f"{edit.index:03d}.json", record)
            print(edit.index, record["verdict"], record.get("cycle"), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output.resolve())
