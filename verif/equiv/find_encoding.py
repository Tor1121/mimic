#!/usr/bin/env python3
"""Find how the netlist stores a state that synthesis re-encoded.

Synthesis may give a small state machine another code than the Verilog
has (here: two bits, three values, became three flip-flops, one for each
value). Then no flip-flop of the netlist is a register of the Verilog and
matching by name ends. This looks for the code by running both designs.

Both designs have been cut at every register that could be matched, so
they share their input ports; the unmatched flip-flops are still in them.
Both are started at their reset values and stepped with the same random
inputs, a few thousand runs side by side, and every pair (value in the
Verilog, value in the netlist) that turns up is written down. If each
value of a register of the Verilog always comes with one and the same
value of some flip-flops of the netlist, that is the code.

Like pair_leftover.py this only proposes. The proof takes the table as a
claim and checks it: that the code holds at reset, that it still holds
after any step from any listed value, and that no unlisted value can be
reached. A table that is wrong or incomplete makes the proof fail.

    find_encoding.py GOLD_CUT.il GATE_CUT.il > CODES.txt
lines:  pair <flip-flop output> <register bit> <0|1>    one bit, as it is or stored inverted
        group <register bits, highest first> | <flip-flop outputs in the netlist>
        code <value of the register bits> <values of the flip-flops>
"""
import random
import re
import sys

FF = re.compile(r"^\$_DFF_([PN])(?:([PN])([01]))?_$")
W = 4096
MASK = (1 << W) - 1


def toks(sig):
    return sig.replace("{", " ").replace("}", " ").split()


class Design:
    def __init__(self, path):
        self.ports, self.driver, self.ffs = set(), {}, []
        cur = None
        for line in open(path):
            t = line.split()
            if not t:
                continue
            if t[0] == "wire" and "input" in t[:-1]:
                self.ports.add(t[-1])
            elif t[0] == "cell":
                cur = {"type": t[1], "conn": {}}
            elif t[0] == "connect" and cur is not None:
                cur["conn"][t[1]] = " ".join(t[2:])
            elif t[0] == "connect":
                sig = line.split(None, 1)[1]
                if sig.lstrip().startswith("{"):
                    left, right = toks(sig[:sig.index("}") + 1]), toks(sig[sig.index("}") + 1:])
                else:
                    left, right = sig.split(None, 1)
                    left, right = toks(left), toks(right)
                if len(left) == len(right):
                    for a, b in zip(left, right):
                        self.driver[a] = ("is", b)
            elif t[0] == "end" and cur is not None:
                m = FF.match(cur["type"])
                if m:
                    self.ffs.append((cur["conn"]["\\Q"], cur["conn"]["\\D"], int(m.group(3) or 0)))
                elif "\\Y" in cur["conn"]:
                    self.driver[cur["conn"]["\\Y"]] = (cur["type"], cur["conn"])
                cur = None
        self.ffs.sort()

    def value(self, sig, inputs, state):
        """Bit-parallel value of a one-bit signal."""
        memo = {}
        stack = [sig]
        while stack:
            n = stack[-1]
            if n in memo:
                stack.pop()
                continue
            if "'" in n and not n.startswith("\\"):
                memo[n] = MASK if n.endswith("1") else 0
            elif n in state:
                memo[n] = state[n]
            elif n in self.ports:
                memo[n] = inputs(n)
            elif n not in self.driver:
                memo[n] = 0                      # undriven: nothing may depend on it
            else:
                kind, c = self.driver[n]
                need = [c] if kind == "is" else [c[p] for p in ("\\A", "\\B", "\\S") if p in c]
                wait = [x for x in need if x not in memo]
                if wait:
                    stack.extend(wait)
                    continue
                v = [memo[x] for x in need]
                if kind == "is":
                    memo[n] = v[0]
                elif kind == "$_NOT_":
                    memo[n] = ~v[0] & MASK
                elif kind == "$_AND_":
                    memo[n] = v[0] & v[1]
                elif kind == "$_OR_":
                    memo[n] = v[0] | v[1]
                elif kind == "$_XOR_":
                    memo[n] = v[0] ^ v[1]
                elif kind == "$_MUX_":
                    memo[n] = (v[0] & ~v[2] | v[1] & v[2]) & MASK
                else:
                    raise SystemExit("find_encoding: a cell it cannot evaluate: %s" % kind)
            if n in memo and stack and stack[-1] == n:
                stack.pop()
        return memo[sig]


def main(gold_path, gate_path, steps=400, seed=1):
    gold, gate = Design(gold_path), Design(gate_path)
    if not gold.ffs and not gate.ffs:
        return 0
    rng = random.Random(seed)
    gs = {q: (MASK if rv else 0) for q, _, rv in gold.ffs}
    hs = {q: (MASK if rv else 0) for q, _, rv in gate.ffs}
    pairs = set()

    def note():
        gv = [gs[q] for q, _, _ in gold.ffs]
        hv = [hs[q] for q, _, _ in gate.ffs]
        for k in range(0, W, 1):
            pairs.add((tuple(v >> k & 1 for v in gv), tuple(v >> k & 1 for v in hv)))

    note()
    for _ in range(steps):
        cache = {}
        density = rng.choice((1, 1, 2, 3))

        def inputs(name):
            if name not in cache:
                v = rng.getrandbits(W)
                for _ in range(density - 1):         # some steps with rare ones, some with rare zeros
                    v &= rng.getrandbits(W)
                cache[name] = v if rng.random() < 0.5 or density == 1 else ~v & MASK
            return cache[name]
        ng = {q: gold.value(d, inputs, gs) for q, d, _ in gold.ffs}
        nh = {q: gate.value(d, inputs, hs) for q, d, _ in gate.ffs}
        gs, hs = ng, nh
        note()

    # registers of the Verilog: bits of one vector belong together
    groups = {}
    for i, (q, _, _) in enumerate(gold.ffs):
        groups.setdefault(re.sub(r"\[\d+\]$", "", q), []).append(i)
    used, rc = set(), 0
    for base, idx in sorted(groups.items()):
        idx.sort(key=lambda i: -int(re.search(r"\[(\d+)\]$", gold.ffs[i][0]).group(1)) if "[" in gold.ffs[i][0] else 0)
        mine = []
        for j in range(len(gate.ffs)):
            if j in used:
                continue
            seen = {}
            if all(seen.setdefault(tuple(g[i] for i in idx), h[j]) == h[j] for g, h in pairs) and len(set(seen.values())) > 1:
                mine.append(j)
        table = {}
        for g, h in pairs:
            table.setdefault(tuple(g[i] for i in idx), set()).add(tuple(h[j] for j in mine))
        if not mine or len({next(iter(v)) for v in table.values()}) != len(table):
            print("no code found for %s" % base, file=sys.stderr)
            rc = 1
            continue
        used.update(mine)
        # the plain case: each flip-flop is one bit of the register, as it is or inverted
        bitwise = {}
        for j in mine:
            for i in idx:
                for inv in (0, 1):
                    if i not in bitwise.values() and all(h[j] == g[i] ^ inv for g, h in pairs):
                        bitwise.setdefault(j, (i, inv))
        if len(bitwise) == len(mine) == len(idx) and len({i for i, _ in bitwise.values()}) == len(idx):
            for j, (i, inv) in sorted(bitwise.items()):
                print("pair %s %s %d" % (gate.ffs[j][0], gold.ffs[i][0], inv))
            continue
        print("group %s | %s" % (" ".join(gold.ffs[i][0] for i in idx), " ".join(gate.ffs[j][0] for j in mine)))
        for code, pat in sorted(table.items()):
            print("code %s %s" % ("".join(map(str, code)), "".join(map(str, next(iter(pat))))))
    for j in sorted(set(range(len(gate.ffs))) - used):
        print("flip-flop %s of the netlist belongs to no code" % gate.ffs[j][0], file=sys.stderr)
        rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
