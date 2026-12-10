#!/usr/bin/env python3
"""Propose which leftover flip-flop of the netlist is which leftover
register of the Verilog, for the flip-flops whose signal carries no name
of the design any more.

Both designs have been cut at the registers that were matched by name, so
those registers are input ports with the same names on both sides. For each
leftover flip-flop this takes the set of ports its next value depends on,
and pairs each flip-flop of the netlist with the register of the Verilog
whose set is most like its own. A register that resets to 1 where the
flip-flop resets to 0 is taken as stored inverted.

This is a guess and is treated as one: the proof that follows checks every
pair (a wrong pair makes it fail), so nothing rests on this file.

    pair_leftover.py GOLD_CUT.il GATE_CUT.il > PAIRS.txt
lines: <flip-flop's output in the netlist> <register> <0|1: stored inverted>
"""
import re
import sys

FF = re.compile(r"^\$_DFF_([PN])(?:([PN])([01]))?_$")
OUT = {"\\Y", "\\Q", "\\X", "\\CO"}


def toks(sig):
    return [t for t in sig.replace("{", " ").replace("}", " ").split() if not t.startswith("[") and "'" not in t]


def load(path):
    drivers, ffs, ports, cur = {}, [], set(), None
    for line in open(path):
        t = line.split()
        if not t:
            continue
        if t[0] == "wire" and "input" in t[:-1]:
            ports.add(t[-1])
        elif t[0] == "cell":
            cur = {"type": t[1], "conn": {}}
        elif t[0] == "connect" and cur is not None:
            cur["conn"][t[1]] = " ".join(t[2:])
        elif t[0] == "connect":
            sig = line.split(None, 1)[1]
            if sig.lstrip().startswith("{"):
                left, right = sig[:sig.index("}") + 1], sig[sig.index("}") + 1:]
            else:
                left, right = sig.split(None, 1)
            for name in toks(left):
                drivers.setdefault(name, []).extend(toks(right))
        elif t[0] == "end" and cur is not None:
            m = FF.match(cur["type"])
            if m:
                ffs.append((cur["conn"]["\\Q"], cur["conn"]["\\D"], m.group(3) or "0"))
            else:
                ins = [x for p, s in cur["conn"].items() if p not in OUT for x in toks(s)]
                for p, s in cur["conn"].items():
                    if p in OUT:
                        for name in toks(s):
                            drivers.setdefault(name, []).extend(ins)
            cur = None
    return drivers, ffs, ports


def support(sig, drivers, ports):
    seen, todo, found = set(), toks(sig), set()
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        seen.add(n)
        if n in ports:
            found.add(n)
        else:
            todo.extend(drivers.get(n, []))
    return found


def main(gold_path, gate_path):
    gd, gf, gp = load(gold_path)
    hd, hf, hp = load(gate_path)
    gs = {q: (support(d, gd, gp), rv) for q, d, rv in gf}
    hs = {q: (support(d, hd, hp), rv) for q, d, rv in hf}
    rc = 0
    used = set()
    for q, (sup, rv) in sorted(hs.items()):
        scored = sorted(((len(sup & s) / max(1, len(sup | s)), g) for g, (s, _) in gs.items()), reverse=True)
        best = [g for sc, g in scored if sc == scored[0][0]] if scored else []
        if len(best) == 1 and scored[0][0] > 0.5 and best[0] not in used:
            used.add(best[0])
            print(q, best[0], int(gs[best[0]][1] != rv))
        else:
            rc = 1
            print("no pair for %s (best %s)" % (q, scored[:2]), file=sys.stderr)
    for g in sorted(set(gs) - used):
        print("no flip-flop for register %s" % g, file=sys.stderr)
    return rc


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
