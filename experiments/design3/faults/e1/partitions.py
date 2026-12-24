#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Replay the complete E1 trace in independent runs split only at hardware resets."""
import argparse
import json
import os
from pathlib import Path
import tempfile
import time

from source import HERE, require, sha, snapshot
from observations import generate
from worker import checked, recipe, tools
from campaign import run_one, save
from invariant import INDEX

TRACE = "50cad7fa7be9c12316764f1b0ab7d4121f1e223b9aae0a795922f069c23b1c4e"
BOUNDARIES = (0, 1176, 4963, 7320, 11671)
RETEST = (INDEX,)


def split(root, edits, rows, anchors):
    chosen = [edits[0], *(edits[i] for i in RETEST)]
    require(BOUNDARIES[-1] == len(rows) and BOUNDARIES[0] == 0, "wrong range")
    full = bytearray()
    for a, b in zip(BOUNDARIES, BOUNDARIES[1:]):
        part = rows[a:b]
        require(a < b and part[0].packed == part[1].packed == 0 and part[2].packed,
                "a run must start at an independent reset")
        require(not a or rows[a-1].packed, "split within a reset")
        vectors = "".join(r.hex() for r in part).encode()
        full.extend(vectors)
        marked = {
            "literal_reads": [(i-a, p, v) for i, p, v in anchors["literal_reads"] if a <= i < b],
            "captured": {k: (n, i-a, v) for k, (n, i, v) in anchors["captured"].items()
                         if a <= i < b},
        }
        spec = recipe(root, part, vectors, marked)
        spec["harness"]["e1/partitions.py"] = sha((HERE / "partitions.py").read_bytes())
        spec["range"] = [a, b]
        yield f"parts/{a}-{b}", chosen, part, spec, marked
    require(sha(full) == TRACE, "segments do not recover the original trace")


def run(out, resume):
    if hasattr(os, "sched_setaffinity"):
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    os.environ["OMP_NUM_THREADS"] = "1"
    out.mkdir(exist_ok=resume, parents=True)
    os.environ["TMPDIR"] = tempfile.tempdir = str(out)
    print("PID", os.getpid(), "target edits", RETEST, flush=True)
    with snapshot() as (root, gen, edits, _):
        rows, full, anchors = generate(root)
        require(sha(full) == TRACE, "changed source vectors")
        jobs = list(split(root, edits, rows, anchors))
        versions = tools()
        for name, chosen, part, spec, marked in jobs:
            dest = out / Path(name).name
            dest.mkdir(exist_ok=resume)
            files = {"tools.json": versions, "anchors.json": marked, "recipe.json": spec}
            vectors = "".join(r.hex() for r in part).encode()
            if (dest / "recipe.json").exists():
                for fname, obj in files.items():
                    require(json.loads((dest / fname).read_bytes()) == json.loads(json.dumps(obj)),
                            "changed restart data " + fname)
                require((dest / "stimulus.hex").read_bytes() == vectors, "changed trace")
            else:
                require(not any(dest.glob("[0-9]*.*")), "missing recipe")
                for fname, obj in files.items():
                    save(dest / fname, obj)
                (dest / "stimulus.hex").write_bytes(vectors)
            for edit in chosen:
                n = edit.index
                log = dest / f"{n:03d}.log"
                fn = dest / f"{n:03d}.json"
                if fn.exists() and resume:
                    checked(edit, json.loads(fn.read_bytes()), log, gen, part)
                    continue
                print(name, n, edit.label, flush=True)
                if log.exists():
                    log.rename(dest / f"{n:03d}.{time.time_ns()}.interrupted.log")
                row = run_one(dest, root, gen, edit, part)
                if not n:
                    require(row["verdict"] == "open" and row["reason"] == "no difference",
                            f"clean check failed in {name} {row}")
                    row["verdict"] = "clean"
                wall = checked(edit, row, log, gen, part)
                save(fn, row)
                print(name, n, row["verdict"], row.get("reason"), f"{wall:.3f} s", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    run(args.output.resolve(), args.resume)
