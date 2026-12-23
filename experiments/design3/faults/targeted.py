#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Use new short sequences where the primary checks left live survivors."""
import argparse
import os
from pathlib import Path
import tempfile

from campaign import recipe, run_one, save
from inventory import HERE, require, sha, snapshot
from vectors import Suite


TARGETS = (175, 178)


class Targeted(Suite):
    def later_wait(self):
        # A direct WAIT at the zero limit fires immediately and takes
        # vector 6. On re-enable the new WAIT gets a full two ticks.
        self.reset("later-wait")
        self.program(0, 0, 0, 0, 0, 0, 0x20c0)
        self.config(0x2e, 0)
        self.config(0x28, 0x400d0000)
        self.write(0x6a, 0x20)
        self.write(0x24, 0x20c2)
        self.read(0x23, 6)
        self.read(2, 1 << 28)
        self.write(2, 1 << 28)
        self.config(0x2e, 1)
        self.write(0, 0x101)
        self.read(2, 0)
        self.read(2, 0)
        self.read(2, 1 << 28)

    def branch_wait(self):
        # The program's WAIT consumed two ticks. Jump to a different
        # WAIT by direct injection. It must still get all four ticks.
        self.reset("branch-wait")
        self.program(0x20c0, 0x20c2)
        self.config(0x2e, 3)
        self.config(0x28, 0x400d0000)
        self.write(0x6a, 0x20)
        self.write(0, 0x101)
        self.edge()
        self.edge()
        self.write(0x24, 1)
        self.read(0x23, 1)
        self.read(2, 0)
        self.read(2, 0)
        self.read(2, 0)
        self.read(2, 1 << 28)

    def groups(self):
        self.later_wait()
        self.branch_wait()
        return self.rows


def suite(root, edits, path):
    chosen = [edits[i] for i in (0, *TARGETS)]
    rows = Targeted(root).groups()
    data = "".join(row.hex() for row in rows).encode()
    path.write_bytes(data)
    spec = recipe(root, sha(data), len(rows))
    spec["harness"]["targeted.py"] = sha((HERE / "targeted.py").read_bytes())
    return chosen, rows, spec


def run(out):
    out.mkdir(exist_ok=False, parents=True)
    os.environ["TMPDIR"] = tempfile.tempdir = str(out)
    with snapshot() as (root, gen, edits):
        chosen, rows, spec = suite(root, edits, out / "stimulus.hex")
        save(out / "recipe.json", spec)
        print(len(rows), "clocks", spec["vectors"], flush=True)
        for edit in chosen:
            result = run_one(out, root, gen, edit, rows)
            if not edit.index:
                require((result["verdict"], result.get("reason")) == ("open", "no difference"),
                        f"clean control failed, see {out}/000.log")
                result["verdict"] = "clean"
            save(out / f"{edit.index:03d}.json", result)
            print(edit.index, result["verdict"], result.get("case", result.get("reason")),
                  result.get("cycle", ""), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.output.resolve())
