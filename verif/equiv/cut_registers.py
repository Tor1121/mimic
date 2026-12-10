#!/usr/bin/env python3
"""Cut a flattened design (RTLIL text from Yosys) at its flip-flops.

Every flip-flop is taken out. In its place the module gets one input port,
the register's value, and four output ports, what the flip-flop was told:

    <register>.ff_q      (input) the value the register holds
    <register>.ff_d      the value it would take at the next clock edge
    <register>.ff_clk    its clock, as a rising edge
    <register>.ff_arst   its asynchronous reset, as active high (0: none)
    <register>.ff_rval   the value that reset gives it

Two designs cut this way have the same registers if they have the same
ports, and they behave the same from then on if the same output ports
carry the same functions of the input ports. That is a question without
time in it, which a solver answers port by port.

    cut_registers.py IN.il OUT.il NAMES.txt            the Verilog side
    cut_registers.py IN.il OUT.il NAMES.txt GOLD.txt   the netlist side

NAMES.txt receives one line for each register: its name, then every other
name the same signal has in the design. The netlist side reads the Verilog
side's list and gives each of its flip-flops the name of the register whose
signal its output is, under any of that signal's names (synthesis keeps one
of them, not always the register's own; place and route may put a buffer
behind the flip-flop and move the name to the buffer's output). A flip-flop
whose output is no register, but whose inverted output is, is that register
stored inverted: synthesis does this for a register that resets to 1,
because the library's flip-flop resets to 0. Anything else is reported and
the exit code is 1.
"""
import re
import sys

FF = re.compile(r"^\$_DFF_([PN])(?:([PN])([01]))?_$")
STORAGE = re.compile(r"dff|latch|DFF|DLATCH|\$sr|\$_SR_|\$ff|\$_FF_|\$mem")


class Classes:
    """Names that are one signal (union-find)."""

    def __init__(self):
        self.up = {}

    def find(self, a):
        root = a
        while self.up.get(root, root) != root:
            root = self.up[root]
        while self.up.get(a, a) != root:
            self.up[a], a = root, self.up[a]
        return root

    def join(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.up[ra] = rb
        self.up.setdefault(rb, rb)


def one_bit(sig):
    return " " not in sig and not sig.startswith("{") and "'" not in sig


def bits(sig, widths):
    """A signal as written in RTLIL, as a list of one-bit names (None for a
    constant bit or anything this does not need to follow)."""
    out = []
    t = sig.replace("{", " ").replace("}", " ").split()
    i = 0
    while i < len(t):
        tok = t[i]
        nxt = t[i + 1] if i + 1 < len(t) else ""
        if "'" in tok and not tok.startswith("\\"):
            out += [None] * int(tok.split("'")[0])
        elif nxt.startswith("["):
            hi, _, lo = nxt.strip("[]").partition(":")
            lo = lo or hi
            out += ["%s [%d]" % (tok, k) for k in range(int(hi), int(lo) - 1, -1)]
            i += 1
        elif widths.get(tok, 1) == 1:
            out.append(tok)
        else:
            out += ["%s [%d]" % (tok, k) for k in range(widths[tok] - 1, -1, -1)]
        i += 1
    return out


def read_codes(path):
    """The re-encoded states (find_encoding.py's output): a list of
    (register bits, flip-flop outputs, {register value: flip-flop values})."""
    groups = []
    for line in open(path) if path else []:
        t = line.split()
        if t and t[0] == "group":
            cut = t.index("|")
            groups.append((t[1:cut], t[cut + 1:], {}))
        elif t and t[0] == "code":
            groups[-1][2][t[1]] = t[2]
    return groups


def main(src, dst, names_out, gold_names=None, only=None, pairs=None, codes=None, unmatch=None, absent=None):
    text = open(src).read().split("\n")
    # the design is the largest module of the file; the others are the library's cells and the
    # macro, as empty boxes, and are copied as they are
    starts = [i for i, line in enumerate(text) if line.startswith("module ")]
    ends = [next(j for j in range(i, len(text)) if text[j] == "end") for i in starts]
    k = max(range(len(starts)), key=lambda n: ends[n] - starts[n])
    before, lines, after = text[:starts[k]], text[starts[k]:ends[k] + 1], text[ends[k] + 1:]
    gold = None
    if gold_names:
        gold = {}                                   # any name of a register's signal -> the register
        for line in open(gold_names):
            t = line.split()
            for name in t:
                gold[name] = t[0]

    only = set(open(only).read().split()) if only else None
    left_in = []
    unmatch = set(open(unmatch).read().split()) if unmatch else set()
    absent = open(absent).read().split() if absent else []
    forced = {}                                     # netlist flip-flop output -> (register, stored inverted)
    for line in open(pairs) if pairs else []:
        t = line.split()
        forced[t[0]] = (t[1], t[2] == "1")
    cells, cur = [], None
    same, max_port, widths = Classes(), 0, {}
    for i, line in enumerate(lines):
        t = line.split()
        if not t:
            continue
        if t[0] == "wire":
            widths[t[-1]] = int(t[t.index("width") + 1]) if "width" in t[:-1] else 1
            for k in ("input", "output", "inout"):
                if k in t[:-1]:
                    max_port = max(max_port, int(t[t.index(k) + 1]))
        elif t[0] == "cell":
            cur = {"type": t[1], "name": t[2], "first": i, "conn": {}}
        elif t[0] == "connect" and cur is not None:
            cur["conn"][t[1]] = " ".join(t[2:])
        elif t[0] == "connect":                     # second names for signals
            sig = line.split(None, 1)[1]
            if sig.lstrip().startswith("{"):
                left, right = sig[:sig.index("}") + 1], sig[sig.index("}") + 1:]
            else:
                left, right = sig.split(None, 1)
                if left.startswith("\\") and right.lstrip().startswith("[") and not right.lstrip().startswith("[ "):
                    # a slice on the left: "\name [3] rest"
                    sl, right = right.split(None, 1)
                    left = left + " " + sl
            a, b = bits(left, widths), bits(right, widths)
            if len(a) == len(b):
                for x, y in zip(a, b):
                    if x is not None and y is not None:
                        same.join(x, y)
        elif t[0] == "end" and cur is not None:
            cur["last"] = i
            cells.append(cur)
            cur = None

    members = {}
    for name in list(same.up):
        members.setdefault(same.find(name), []).append(name)

    def names_of(sig):
        return members.get(same.find(sig), [sig])

    inverted_of = {}                                # signal -> outputs of inverters fed by it
    for c in cells:
        if c["type"] == "$_NOT_" and one_bit(c["conn"]["\\A"]):
            inverted_of.setdefault(same.find(c["conn"]["\\A"]), []).append(c["conn"]["\\Y"])

    drop, new, records, problems = set(), [], [], []
    count = {"not": 0, "inverted": 0}

    def inverter(a, y):
        count["not"] += 1
        new.append("  cell $_NOT_ $cut$not$%d\n    connect \\A %s\n    connect \\Y %s\n  end" % (count["not"], a, y))

    def port(kind, name, sig=None, invert=False):
        nonlocal max_port
        max_port += 1
        new.insert(0, "  wire %s %d %s" % (kind, max_port, name))
        if sig is None:
            return
        if invert:
            inverter(sig, name)
        else:
            new.append("  connect %s %s" % (name, sig))

    def wire():
        count["wire"] = count.get("wire", 0) + 1
        name = "$cut$w$%d" % count["wire"]
        new.insert(0, "  wire %s" % name)
        return name

    def gate2(kind, a, b):
        y = wire()
        new.append("  cell %s $cut$g$%d\n    connect \\A %s\n    connect \\B %s\n    connect \\Y %s\n  end" % (
            kind, count["wire"], a, b, y))
        return y

    def inv(a):
        y = wire()
        inverter(a, y)
        return y

    def any_of(sigs):
        out = "1'0"
        for x in sigs:
            out = x if out == "1'0" else gate2("$_OR_", out, x)
        return out

    def is_value(sigs, value):
        """1 when the signals, highest first, spell `value`."""
        out = "1'1"
        for x, bit in zip(sigs, value):
            lit = x if bit == "1" else inv(x)
            out = lit if out == "1'1" else gate2("$_AND_", out, lit)
        return out

    def normal(c, which):
        """A flip-flop's clock as a rising edge, or its reset as active high."""
        m = FF.match(c["type"])
        if which == "clk":
            return inv(c["conn"]["\\C"]) if m.group(1) == "N" else c["conn"]["\\C"]
        if m.group(2) is None:
            return "1'0"
        return inv(c["conn"]["\\R"]) if m.group(2) == "N" else c["conn"]["\\R"]

    # A state that synthesis re-encoded. Both sides get the same ports: the
    # register's bits as the Verilog has them. On the netlist side the
    # flip-flops are fed the code of those bits, and their next values are
    # decoded back. Only the listed values are let in (anything else is
    # replaced by the reset value on both sides), and two extra outputs say
    # that neither side can step out of the list.
    by_q = {c["conn"].get("\\Q"): c for c in cells if FF.match(c["type"])}
    in_group = set()
    for reg_bits, ff_qs, table in read_codes(codes):
        base = re.sub(r"\[\d+\]$", "", reg_bits[0]) + ".code"
        mine = reg_bits if gold is None else ff_qs
        if any(q not in by_q for q in mine):
            problems.append("re-encoded state %s: a flip-flop of it is not in this design" % base)
            continue
        ffs = [by_q[q] for q in mine]
        raw_reset = "".join(FF.match(c["type"]).group(3) or "0" for c in ffs)
        if gold is None:
            reset_value = raw_reset
        else:
            back = {pattern: value for value, pattern in table.items()}
            if raw_reset not in back or len(back) != len(table):
                problems.append("re-encoded state %s: the flip-flops' reset values are no listed code" % base)
                continue
            reset_value = back[raw_reset]
        if reset_value not in table:
            problems.append("re-encoded state %s: its reset value is not listed" % base)
            continue
        for c in ffs:
            in_group.add(c["conn"]["\\Q"])
            for k in range(c["first"], c["last"] + 1):
                drop.add(k)
        ins = []
        for name in reg_bits:
            port("input", name + ".ff_q")
            ins.append(name + ".ff_q")
        listed = any_of(is_value(ins, v) for v in sorted(table))
        clean = []
        for x, r in zip(ins, reset_value):          # the value, or the reset value if it is not a listed one
            clean.append(gate2("$_OR_", gate2("$_AND_", listed, x), gate2("$_AND_", inv(listed), "1'" + r)))
        if gold is None:
            for c, x in zip(ffs, clean):
                new.append("  connect %s %s" % (c["conn"]["\\Q"], x))
            nxt = [c["conn"]["\\D"] for c in ffs]
            for i, name in enumerate(reg_bits):
                port("output", name + ".ff_d", nxt[i])
                port("output", name + ".ff_clk", normal(ffs[i], "clk"))
                port("output", name + ".ff_arst", normal(ffs[i], "arst"))
                port("output", name + ".ff_rval", "1'" + reset_value[i])
            port("output", base + ".stays_listed", any_of(is_value(nxt, v) for v in sorted(table)))
            port("output", base + ".netlist_stays_listed", "1'1")
            for j in range(len(ff_qs)):
                port("output", base + ".ff%d_clk" % j, normal(ffs[0], "clk"))
                port("output", base + ".ff%d_arst" % j, normal(ffs[0], "arst"))
        else:
            for j, c in enumerate(ffs):
                new.append("  connect %s %s" % (c["conn"]["\\Q"], any_of(
                    is_value(clean, v) for v, pattern in sorted(table.items()) if pattern[j] == "1")))
            nxt = [c["conn"]["\\D"] for c in ffs]
            hit = {v: is_value(nxt, pattern) for v, pattern in sorted(table.items())}
            for i, name in enumerate(reg_bits):
                port("output", name + ".ff_d", any_of(h for v, h in hit.items() if v[i] == "1"))
                port("output", name + ".ff_clk", normal(ffs[0], "clk"))
                port("output", name + ".ff_arst", normal(ffs[0], "arst"))
                port("output", name + ".ff_rval", "1'" + reset_value[i])
            port("output", base + ".stays_listed", "1'1")
            port("output", base + ".netlist_stays_listed", any_of(hit.values()))
            for j, c in enumerate(ffs):
                port("output", base + ".ff%d_clk" % j, normal(c, "clk"))
                port("output", base + ".ff%d_arst" % j, normal(c, "arst"))
        count["coded"] = count.get("coded", 0) + len(reg_bits)

    seen = set()
    for c in cells:
        m = FF.match(c["type"])
        if m and c["conn"]["\\Q"] in in_group:
            continue
        if not m:
            if STORAGE.search(c["type"]):
                problems.append("a storage cell this tool does not cut: %s %s" % (c["type"], c["name"]))
            continue
        clk_pol, rst_pol, rst_val = m.groups()
        q, d, clk = c["conn"]["\\Q"], c["conn"]["\\D"], c["conn"]["\\C"]
        if not one_bit(q) or widths.get(q, 1) != 1:
            problems.append("flip-flop %s: output %s is not one wire" % (c["name"], q))
            continue
        state, inverted = q, False
        if gold is not None:
            direct = {gold[n] for n in names_of(q) if n in gold} - unmatch
            through = {gold[n] for y in inverted_of.get(same.find(q), []) for n in names_of(y) if n in gold} - unmatch
            if q in forced:
                state, inverted = forced[q]
                count["inverted"] += inverted
            elif len(direct) == 1:
                state = direct.pop()
            elif not direct and len(through) == 1:
                state, inverted = through.pop(), True
                count["inverted"] += 1
            elif not direct | through:
                left_in.append(q)                    # stays a flip-flop; the caller decides what that means
                continue
            else:
                problems.append("flip-flop %s with output %s: more than one register fits: %s" % (
                    c["name"], q, " ".join(sorted(direct | through))))
                continue
        elif q in absent:
            # a register the netlist does not have: its value becomes an input and nothing more.
            # The comparison then holds only if no output depends on it.
            for k in range(c["first"], c["last"] + 1):
                drop.add(k)
            port("input", q + ".ff_q")
            new.append("  connect %s %s" % (q, q + ".ff_q"))
            count["absent"] = count.get("absent", 0) + 1
            continue
        elif only is not None and q not in only:
            left_in.append(q)
            continue
        if state in seen:
            problems.append("two flip-flops for the register %s" % state)
            continue
        seen.add(state)
        for k in range(c["first"], c["last"] + 1):
            drop.add(k)
        port("input", state + ".ff_q")
        if inverted:
            inverter(state + ".ff_q", q)
        else:
            new.append("  connect %s %s" % (q, state + ".ff_q"))
        port("output", state + ".ff_d", d, invert=inverted)
        port("output", state + ".ff_clk", clk, invert=(clk_pol == "N"))
        if rst_pol is None:
            port("output", state + ".ff_arst", "1'0")
            port("output", state + ".ff_rval", "1'0")
        else:
            port("output", state + ".ff_arst", c["conn"]["\\R"], invert=(rst_pol == "N"))
            port("output", state + ".ff_rval", "1'%d" % (int(rst_val) ^ int(inverted)))
        records.append([state] + sorted(set(names_of(q)) - {state}))

    if gold is not None:
        for name in absent:                          # the same input on this side, unused
            port("input", name + ".ff_q")
            count["absent"] = count.get("absent", 0) + 1
    last_end = len(lines) - 1
    out = [line for i, line in enumerate(lines[:last_end]) if i not in drop]
    open(dst, "w").write("\n".join(before + out + new + lines[last_end:] + after))
    open(names_out, "w").write("".join(" ".join(r) + "\n" for r in sorted(records)))
    print("%s: %d flip-flops cut, %d of them stored inverted; %d register bits in another code; "
          "%d registers the netlist does not have; %d left as flip-flops" % (
              src, len(records), count["inverted"], count.get("coded", 0), count.get("absent", 0), len(left_in)))
    for q in sorted(left_in):
        print("LEFT:", q, " ".join(n for n in names_of(q) if n != q and not re.match(r"\\\\(net|_)\\d", n))[:160])
    for p in problems[:30]:
        print("PROBLEM:", p)
    if len(problems) > 30:
        print("... and %d more" % (len(problems) - 30))
    return 1 if problems else 0


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("names_out")
    ap.add_argument("--gold-names", help="the Verilog side's NAMES.txt: this run is the netlist side")
    ap.add_argument("--only", help="Verilog side: cut only the registers named in this file")
    ap.add_argument("--pairs", help="netlist side: flip-flops given a register by hand or by pair_leftover.py")
    ap.add_argument("--codes", help="re-encoded states (find_encoding.py)")
    ap.add_argument("--unmatch", help="netlist side: registers not to be matched by name (their bits were re-encoded)")
    ap.add_argument("--absent", help="registers of the Verilog that the netlist does not have")
    a = ap.parse_args()
    sys.exit(main(a.src, a.dst, a.names_out, a.gold_names, a.only, a.pairs, a.codes, a.unmatch, a.absent))
