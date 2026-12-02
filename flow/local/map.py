#!/usr/bin/env python3
"""Where is the congestion, and what is placed there?

    flow/local/map.py flow/local/<run>

Reads the global router's congestion report and the instance dump written by
pnr.tcl, and prints two maps of the block on a coarse grid: overflowing
routing cells per bin, and which part of the design owns each bin (by the
state elements placed there: s = state machine registers, f = FIFO,
m = program memory, c = configuration; the digit is the machine).
"""
import collections
import re
import sys

run = sys.argv[1]
W, H, NX, NY = 1724.16, 710.64, 48, 18

over = collections.Counter()
srcs = collections.Counter()
for m in re.finditer(r"srcs: (.*)\n\s*comment: capacity:(\d+) usage:(\d+) overflow:(\d+)\n\s*bbox = \(([\d.]+), ([\d.]+)\)", open(f"{run}/congestion.rpt").read()):
    x, y = float(m.group(5)), float(m.group(6))
    over[(min(int(x / W * NX), NX - 1), min(int(y / H * NY), NY - 1))] += int(m.group(4))
    for n in m.group(1).split():
        srcs[n] += 1

own = collections.defaultdict(collections.Counter)
kinds = collections.Counter()
for line in open(f"{run}/instances.txt"):
    p = line.split()
    if len(p) < 4:
        continue
    name = p[3].replace("\\", "")
    m = re.match(r"u_core\.g_sm\[(\d)\]\.(\w+)", name)
    if m:
        part = m.group(2)
        k = "f" if part == "u_fifo" else "m" if part == "g_word" else \
            "c" if part.startswith("u_") and part != "u_sm" else "s"
        label = k + m.group(1)
    elif name.startswith("u_spi"):
        label = "SP"
    elif name.startswith("u_core"):
        label = "GL"
    else:
        continue
    b = (min(int(int(p[0]) / 1000 / W * NX), NX - 1), min(int(int(p[1]) / 1000 / H * NY), NY - 1))
    own[b][label] += 1
    kinds[label] += 1

print("overflow per bin (. none, digits = tens, # = 100 or more), total", sum(over.values()))
for y in reversed(range(NY)):
    print("".join("." if not over[(x, y)] else "#" if over[(x, y)] >= 100 else str(over[(x, y)] // 10) for x in range(NX)))
print("\nowner of each bin")
for y in reversed(range(NY)):
    print(" ".join(own[(x, y)].most_common(1)[0][0] if own[(x, y)] else ".." for x in range(NX)))
tot = collections.Counter()
for b, n in over.items():
    if own[b]:
        tot[own[b].most_common(1)[0][0]] += n
print("\noverflow by owner:", dict(tot.most_common()))
print("nets most often in overflowing cells:", [f"{n}:{c}" for n, c in srcs.most_common(14)])
