# SPDX-License-Identifier: Apache-2.0
"""Plant every generator edit touching Verilog added or replaced since main.

Use the pinned experiment's compiler guards, board snapshots and four-state
checker. This is a separate, finite external trace, not an equivalence test.
"""
import argparse
from collections import Counter
from pathlib import Path
import re
import subprocess
import sys

import mutate

MAIN = "d369219d12dfeaa5d33544c8aad8f9f680310ed1"
LAB = "25a1fff418cd6f2331195b4dfbae7309fe1f4255"
FILES = {"mimic_core.v": 91, "mimic_mrx.v": 103, "mimic_regs.vh": 6,
         "mimic_sm.v": 188, "mimic_store.v": 29}


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def inventory():
    from inventory import Edit, require, sha
    root = mutate.ROOT
    opts = ("--diff-algorithm=myers", "--indent-heuristic", "--no-color", "--no-ext-diff",
            "--no-textconv", "--no-renames", "--inter-hunk-context=0")
    paths = git(root, "diff", *opts, "--name-only", MAIN, "HEAD", "--", "src/*.v", "src/*.vh")
    require(paths.splitlines() == ["src/" + f for f in FILES], "changed file list")
    yield Edit(0, mutate.NONE, sha((mutate.SRC / mutate.NONE[0]).read_bytes()))
    index = 0
    for name, count in FILES.items():
        diff = git(root, "diff", *opts, "-U0", MAIN, "HEAD", "--", "src/" + name)
        lines = set()
        for start, size in re.findall(r"^@@ .*?\+(\d+)(?:,(\d+))? @@", diff, re.M):
            lines.update(range(int(start), int(start) + int(size or 1)))
        body = (mutate.SRC / name).read_text()
        previous = index
        for token in mutate.all_candidates([name]):
            _, pos, length, replacement, label = token
            first = int(label.split(":")[1])
            last = body.count("\n", 0, pos + length) + 1
            if lines.isdisjoint(range(first, last + 1)):
                continue
            changed = body[:pos] + replacement + body[pos + length:]
            require(changed != body, label)
            index += 1
            yield Edit(index, token, sha(changed.encode()))
        require(index - previous == count, "edit count changed for " + name)


def traces():
    from observations import generate
    from vectors import Suite
    from mimic import regs as r
    from mimic.peers_eth import Cable

    s = Suite(mutate.ROOT)
    s.reset("two-addresses")
    for addr in (r.PIN_MATCH, r.PIN_MATCH_B):
        s.read(addr, 0)
        value = 0x30001 if addr == r.PIN_MATCH else 0x30002
        s.config(addr, value)
        s.read(addr, value)
    for mode in (0, 8, 16, 24):
        s.write(r.PIO_COMPAT, mode)
        for pads in range(8):
            s.read(r.PINS, pins=pads)

    for mode in (0, 1, 2):
        s.reset(f"line-{mode}")
        s.read(r.MRX_CLOCK, 0)
        s.write(r.MRX_CLOCK, mode)
        s.config(r.CODER_CTRL, (1 << r.CODER_PAIR_EN_LSB) | (1 << r.CODER_MANCH_LSB)
                 | (6 << r.CODER_PAIR_LSB))
        s.write(r.MRX_CLOCK, mode ^ 1)
        s.read(r.MRX_CLOCK, mode)
        cable = Cable(sample_ns=1000 / (48 if mode else 40), seed=13)
        cable.send(bytes(range(12)), gap=500)
        for _ in range(1100):
            s.read(r.PINS, pins=cable.sample() << 6)
    s.pages()
    # Force requests take effect one edge after the write on E1.
    s.reset("sticky")
    s.write(r.PIO_COMPAT, 1)
    s.config(0x25, 4 << 26)
    s.config(0x35, 4 << 26 | 8 << 20)
    s.config(0x31, 7 << 19 | 3 << 17)
    for addr, word, reg, value in ((0x34, 0xe005, 7, 5), (0x24, 0xe00e, 7, 5),
                                   (0x34, 0xe08b, 8, 11), (0x24, 0xe000, 7, 0),
                                   (0x24, 0xe081, 8, 11)):
        s.write(addr, word)
        s.edge()
        s.read(reg, value)
    levels = 0
    for data in (0x8c, 0x04, 0x88, 0xb6, 0x82, 0x00):
        s.write(0x36, data)
        for addr, word in ((0x34, 0x80a0), (0x34, 0x6008), (0x24, 0xe00f)):
            s.write(addr, word)
            s.edge()
        levels = data if data & 0x80 else (levels & 0xf0) | 0x0f
        s.read(7, levels)
    measured, _, _ = generate(mutate.ROOT)
    return s.rows + measured


def main(lab, out):
    if git(lab, "rev-parse", "HEAD") != LAB or git(lab, "status", "--porcelain", "-uno"):
        raise ValueError("Use the clean reference checkout")
    git(mutate.ROOT, "diff", "--exit-code", "HEAD", "--", "src", "sw/mimic")
    faults = lab / "experiments/design3/faults"
    sys.path[:0] = [str(faults / "e1"), str(faults), str(mutate.ROOT / "sw")]
    from campaign import run_one, save
    from inventory import require

    edits = list(inventory())
    rows = traces()
    out.mkdir()
    (out / "stimulus.hex").write_text("".join(r.hex() for r in rows))
    print(len(rows), "cycles", len(edits) - 1, "edits", flush=True)
    counts = Counter()
    for edit in edits:
        row = run_one(out, mutate.ROOT, mutate, edit, rows)
        if not edit.index:
            require((row["verdict"], row.get("reason")) == ("open", "no difference"), row)
            row["verdict"] = "clean"
        save(out / f"{edit.index:03d}.json", row)
        counts[row["verdict"]] += 1
        print(edit.index, row["verdict"], edit.label, flush=True)
    print(dict(counts))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    main(args.reference.resolve(), args.output.resolve())
