#!/usr/bin/env python3
"""Structural check of every latch in a gate-level netlist of the chip.

    verif/netlist/check_latches.py flow/reports/chip_gl.v

Host-written state is held in latches (src/mimic_cfg.v). They are safe only
if three things are true of the netlist that is built, whatever synthesis did
with the RTL:

  1. the enable of every latch is one flip-flop (the write sequencer's
     `sw_go`) combined with a small set of other flip-flops (its address
     registers, which the RTL holds still around `sw_go`; lockstep checks
     that part);
  2. every path from that flip-flop to an enable has the same polarity and
     passes through no XOR or multiplexer select, so the enable rises once
     and falls once and cannot glitch;
  3. the data input of every latch comes only from one register of
     flip-flops, and all the latch resets are one signal.

The script walks the fan-in of each latch back to flip-flops and checks
exactly that. The only name it relies on is `sw_go`. It reads a flat structural Verilog netlist of IHP sg13cmos5l
cells: the Yosys one from `make gl`, or the flow's final netlist.
"""
import re
import sys

OUTPUTS = {"X", "Y", "Q", "Q_N", "L_HI", "L_LO"}
INVERTING = re.compile(r"^(inv|nand\d|nor\d|a\d+oi|o\d+ai|einvn)")
BINATE = re.compile(r"^(xor|xnor)")


def parse(path):
    text = open(path).read()
    alias = {}
    for dst, src in re.findall(r"^\s*assign\s+(\S+(?: \[\d+\])?)\s*=\s*(\S+(?: \[\d+\])?)\s*;", text, re.M):
        alias[clean(dst)] = clean(src)
    cells = []
    for kind, pins in re.findall(r"^\s*sg13cmos5l_(\w+)\s+\S+\s*\((.*?)\);", text, re.M | re.S):
        conn = {p: clean(n) for p, n in re.findall(r"\.(\w+)\(\s*([^()]*?)\s*\)", pins)}
        cells.append((kind, conn))
    return cells, alias


def clean(net):
    return net.replace("\\", "").replace(" ", "")


def polarity(kind, pin):
    """+1, -1 or 0 (binate) for a path from input `pin` to the cell's output."""
    if BINATE.match(kind) or (kind.startswith("mux") and pin.startswith("S")):
        return 0
    sign = -1 if INVERTING.match(kind) else 1
    return -sign if pin.endswith("_N") else sign


def main():
    cells, alias = parse(sys.argv[1])

    def root(net):
        while net in alias:
            net = alias[net]
        return net

    driver = {}
    for kind, conn in cells:
        for pin, net in conn.items():
            if pin in OUTPUTS:
                driver[root(net)] = (kind, conn)

    def cone(net, sign=1, seen=None, out=None):
        """Sources of `net` as {(source net, polarity)}; polarity 0 = binate."""
        seen = set() if seen is None else seen
        out = set() if out is None else out
        net = root(net)
        if (net, sign) in seen:
            return out
        seen.add((net, sign))
        if net not in driver:
            out.add((net, sign))                       # a port or a constant
            return out
        kind, conn = driver[net]
        if kind.startswith(("dfr", "sdf", "dlh", "dll")) or kind.startswith("tie"):
            out.add((net if not kind.startswith("tie") else "const", sign))
            return out
        for pin, src in conn.items():
            if pin not in OUTPUTS:
                cone(src, sign * polarity(kind, pin), seen, out)
        return out

    def is_flop(net):
        return net in driver and driver[net][0].startswith(("dfr", "sdf"))

    latches = [conn for kind, conn in cells if kind.startswith(("dlh", "dll"))]
    print(f"{len(latches)} latches")
    if not latches:
        print("no latches in this netlist")
        return 1
    enable_cones = {}
    for conn in latches:
        gate = root(conn.get("GATE") or conn.get("GATE_N"))
        if gate not in enable_cones:
            enable_cones[gate] = cone(gate)
    # every enable must depend on the sequencer's `go` flip-flop ...
    common = set.intersection(*[{n for n, s in c} for c in enable_cones.values()])
    common.discard("const")
    ok = True
    # ... told apart from the address bits (which every enable decodes too) by
    # its name; pass another as the second argument if the netlist renamed it
    want = sys.argv[2] if len(sys.argv) > 2 else "sw_go"
    named = [n for n in common if n.endswith(want)]
    if len(named) != 1:
        print(f"FAIL: no single '{want}' among the signals common to all enables: {sorted(common)[:8]}")
        return 1
    go = named[0]
    address = set()
    for gate, c in enable_cones.items():
        signs = {s for n, s in c if n == go}
        if signs != {1}:
            ok = False
            print(f"FAIL: {go} reaches enable {gate} with polarity {sorted(signs)} (0 = through an XOR or a mux select)")
        address |= {n for n, s in c if n not in (go, "const")}
    data, resets = set(), set()
    for conn in latches:
        data |= {n for n, s in cone(conn["D"]) if n != "const"}
        if "RESET_B" in conn:
            resets |= {n for n, s in cone(conn["RESET_B"])}
    for name, nets, limit in (("enable decode", address, 20), ("data", data, 32)):
        not_flops = sorted(n for n in nets if not is_flop(n))
        if not_flops or len(nets) > limit:
            ok = False
            print(f"FAIL: {name} depends on {len(nets)} signals, not flip-flops: {not_flops[:4]}")
    if not is_flop(go) or go in data or go in address or (address & data):
        ok = False
        print("FAIL: go, the decode registers and the data register are not three separate sets of flip-flops")
    if len(resets) != 1:
        ok = False
        print(f"FAIL: latch resets come from {sorted(resets)[:4]}")
    print(f"{len(enable_cones)} distinct enables, each a function of {go} and of {len(address)} address flip-flops only")
    print(f"{go} reaches every enable with one polarity, through no XOR and no multiplexer select")
    print(f"data inputs come from {len(data)} flip-flops; reset is {sorted(resets)[0] if resets else '?'}")
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
