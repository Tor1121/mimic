"""Differential test: the Mimic reference model against rp2040js.

rp2040js is the RP2040 emulator behind Wokwi. Its PIO was written by other
people from the same datasheet, which makes it a second opinion on what each
instruction does: where the two agree, a misreading would have to be shared.

What is compared. rp2040js is not cycle accurate (a delay only adds to a
counter, an instruction injected with EXEC runs inside the same step), so the
comparison is by instruction, not by clock: one state machine runs a random
program in both, and after every completed instruction fetched from memory the
two must agree on PC, X, Y, both shift registers and their counters, how many
TX words have been consumed, the IRQ flags, the pin and direction latches, and
every word pushed to the RX FIFO. Timing is the lockstep test's job.

Known differences. Where the two are known to disagree, the run is compared up
to that instruction and then stopped, and the reason is counted. Every reason
is listed in KNOWN with which side follows the datasheet; the summary printed
at the end says how often each one cut a run short, so nothing is hidden by
the filter.

    python3 differential.py --cases 3000 --seed 1
"""

import argparse
import collections
import json
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))

from mimic import isa                      # noqa: E402
from mimic import regs as R                # noqa: E402
from mimic.model import Mimic              # noqa: E402

KNOWN = {
    "wait-jmppin": "WAIT source 3 is `wait jmppin` (PIO version 1, RP2350); rp2040js "
                   "models version 0 and ignores it",
    "mov-pindirs": "MOV destination 3 is `mov pindirs` (PIO version 1); rp2040js discards it",
    "pin30-31": "rp2040js has 30 GPIOs and never completes a WAIT on pin 30 or 31; "
                "Mimic reads them as 0",
    "iffull-without-autopush": "rp2040js honours `push iffull` only when autopush is on; "
                               "the datasheet makes no such condition (Mimic follows the datasheet)",
    "ifempty-without-autopull": "rp2040js honours `pull ifempty` only when autopull is on; "
                                "the datasheet makes no such condition (Mimic follows the datasheet)",
    "pull-barrier": "PULL with autopull on and the OSR full: a no-op on Mimic (datasheet: 'PULL "
                    "is a no-op when the OSR is full', and why pico-sdk drains with `out null, 32`); "
                    "rp2040js pulls and loses the word",
    "autopull-race": "the program looks at the OSR, its counter or the TX level right after it "
                     "ran empty with autopull on. Mimic has refilled it in the background "
                     "(datasheet 3.5.4.2); rp2040js refills at the next OUT. The datasheet calls "
                     "this read undefined",
    "out-stall-pc": "`out pc` or `out exec` that had to wait for TX data: rp2040js then also "
                    "steps the PC, or runs the EXEC one instruction late",
    "out-stall-sideset": "`out pins` that had to wait for TX data, with side-set on the same "
                         "pins: rp2040js applies the side-set first and the OUT later, so the OUT "
                         "wins; the datasheet gives side-set priority",
    "out-exec-32": "`out exec, 32` followed by a read of the OSR in the same rp2040js step "
                   "(see out32 below)",
    "exec-loop": "an EXEC'd instruction that EXECs itself forever; rp2040js overflows its stack",
}


# ------------------------------------------------------------------ generator
def gen_instr(r, cfg):
    """One instruction. Mostly meaningful ones, some arbitrary bit patterns."""
    if r.random() < 0.04:
        return r.getrandbits(16)
    op = r.choice([0, 0, 0, 1, 2, 2, 2, 3, 3, 3, 4, 4, 5, 5, 5, 6, 7, 7])
    ds = r.choice([0, 0, 0, r.getrandbits(5), r.getrandbits(5)])
    arg = r.getrandbits(8)
    if op == isa.OP_JMP:
        cond = r.choice([0, 1, 2, 2, 3, 4, 4, 5, 6, 7])
        arg = (cond << 5) | r.getrandbits(5)
    elif op == isa.OP_WAIT:
        src = r.choice([0, 1, 2, 2]) if r.random() < 0.97 else 3
        idx = r.choice([r.randrange(16), r.randrange(24), r.getrandbits(5)])
        if src == 2:
            idx = r.choice([r.randrange(8), 0x10 | r.randrange(8), r.getrandbits(5)])
        arg = (r.getrandbits(1) << 7) | (src << 5) | idx
    elif op in (isa.OP_IN, isa.OP_OUT):
        arg = (r.getrandbits(3) << 5) | r.choice([1, 1, 2, 3, 4, 7, 8, 8, 16, 0, r.getrandbits(5)])
    elif op == isa.OP_PUSHPULL:
        arg = r.getrandbits(3) << 5
        if r.random() < 0.05:
            arg |= r.getrandbits(5)
    elif op == isa.OP_MOV:
        dest = r.choice([0, 1, 1, 2, 2, 4, 5, 6, 6, 7, 7]) if r.random() < 0.97 else 3
        arg = (dest << 5) | (r.choice([0, 0, 1, 2, 3]) << 3) | r.getrandbits(3)
    elif op == isa.OP_IRQ:
        arg = (r.getrandbits(2) << 5) | r.choice([r.randrange(8), 0x10 | r.randrange(8),
                                                  r.getrandbits(5)])
        if r.random() < 0.03:
            arg |= 0x80
    else:
        arg = (r.choice([0, 0, 1, 1, 2, 2, 4, r.getrandbits(3)]) << 5) | r.getrandbits(5)
    return isa.encode(op, arg, ds)


def gen_case(r, ident, max_instr):
    autopush = r.random() < 0.4
    autopull = r.random() < 0.35
    th = lambda: r.choice([0, 0, 1, 3, 8, 8, 16, 24, 31, r.getrandbits(5)])
    shiftctrl = (autopush << 16) | (autopull << 17) | (r.getrandbits(1) << 18) \
        | (r.getrandbits(1) << 19) | (th() << 20) | (th() << 25)

    def span(max_count):
        """A pin base and count that do not wrap past pin 31 (rp2040js does not wrap)."""
        count = r.choice([0, 1, 1, 2, 3, 4, 5, 8, 16, 32, r.randrange(33)])
        count = min(count, max_count)
        base = r.choice([r.randrange(16), r.randrange(16), r.getrandbits(5)])
        return min(base, 32 - count), count
    out_base, out_count = span(32)
    set_base, set_count = span(5)
    side_base, side_count = span(5)
    side_en = side_count > 0 and r.random() < 0.4
    pinctrl = out_base | (set_base << 5) | (side_base << 10) | (r.getrandbits(5) << 15) \
        | (out_count << 20) | (set_count << 26) | (side_count << 29)

    lo, hi = sorted((r.getrandbits(5), r.getrandbits(5)))
    if r.random() < 0.5:
        lo, hi = 0, 31
    status_n = r.choice([0, 1, 2, 3, 4, 5, r.getrandbits(4)])
    jmp_pin = r.choice([r.randrange(16), r.randrange(24), r.getrandbits(5)])
    execctrl = status_n | (r.getrandbits(1) << 4) | (lo << 7) | (hi << 12) | (jmp_pin << 24) \
        | (r.getrandbits(1) << 29) | (side_en << 30)

    cfg = None
    prog = [gen_instr(r, cfg) for _ in range(32)]
    word = lambda: r.choice([r.getrandbits(32), r.getrandbits(32), r.getrandbits(32),
                             gen_instr(r, cfg), 0, 0xFFFFFFFF, r.getrandbits(8)])
    sched = sorted({r.randrange(max_instr): r.getrandbits(16)
                    for _ in range(r.choice([0, 0, 2, 8, max_instr // 4]))}.items())
    return {"id": ident, "sm": r.randrange(4), "prog": prog, "prog_base": r.getrandbits(6),
            "execctrl": execctrl, "shiftctrl": shiftctrl, "pinctrl": pinctrl,
            "preload": r.choice([0, 0, 1, 2, 4]), "stream": [word() for _ in range(48)],
            "pads0": r.getrandbits(16), "pad_sched": [list(p) for p in sched],
            "max_instr": max_instr}


def example_programs(root):
    """Every program in every .pio file under `root`, assembled by mimic-asm."""
    from mimic.asm import assemble
    found = []
    for d, _, files in sorted(os.walk(root)):
        for name in sorted(files):
            if name.endswith(".pio"):
                with open(os.path.join(d, name)) as f:
                    found += [(name, p) for p in assemble(f.read()).values() if p.instructions]
    return found


def gen_example_case(r, ident, prog, max_instr):
    """A real program with its own wrap and side-set settings; everything the
    program does not fix (pin mapping, shift directions, thresholds, data) is random."""
    c = gen_case(r, ident, max_instr)
    origin = max(prog.origin, 0)
    mem = [0xA042] * 32                                   # nop
    for i, w in enumerate(prog.instructions):
        mem[(origin + i) % 32] = w
    c["prog"] = mem
    count = prog.sideset_size
    base = min((c["pinctrl"] >> 10) & 31, 32 - count)
    c["pinctrl"] = (c["pinctrl"] & ~(0x1F << 10) & ~(7 << 29) & 0xFFFFFFFF) | (base << 10) \
        | (count << 29)
    c["execctrl"] = (c["execctrl"] & ~(0x1F << 7) & ~(0x1F << 12) & ~(3 << 29)) \
        | ((origin + prog.wrap_target) << 7) | ((origin + prog.wrap) << 12) \
        | (int(prog.sideset_pindirs) << 29) | (int(prog.sideset_opt) << 30)
    c["start"] = origin
    return c


# ---------------------------------------------------------- known differences
def known_difference(instr, sm, tx_level, fresh):
    """Name of the known difference this instruction would run into, or None.

    `sm` is Mimic's state before the instruction. `fresh` says the OSR was
    refilled by background autopull and no OUT or PULL has run since: at that
    point rp2040js still holds the old, empty OSR.
    """
    op, arg = instr >> 13, instr & 0xFF
    idx, hi = arg & 0x1F, arg >> 5
    if op == isa.OP_JMP:
        if hi == 7 and fresh:
            return "autopull-race"
    elif op == isa.OP_WAIT:
        src = hi & 3
        if src == 3:
            return "wait-jmppin"
        if src != isa.WAIT_IRQ:
            n = idx if src == isa.WAIT_GPIO else (idx + sm.in_base) & 31
            if n >= 30:
                return "pin30-31"
    elif op == isa.OP_OUT:
        if hi == isa.OUT_EXEC and idx == 0:
            return "out-exec-32"
    elif op == isa.OP_PUSHPULL and idx == 0:
        if arg & 0x80:
            if arg & 0x40 and not sm.autopull and sm.osr_cnt < sm.pull_thresh:
                return "ifempty-without-autopull"
            if sm.autopull and not arg & 0x40 and sm.osr_cnt == 0 and not fresh:
                return "pull-barrier"
        elif arg & 0x40 and not sm.autopush and sm.isr_cnt < sm.push_thresh:
            return "iffull-without-autopush"
    if op in (isa.OP_IN, isa.OP_MOV):
        src = hi if op == isa.OP_IN else arg & 7
        if op == isa.OP_MOV and hi == 3:
            return "mov-pindirs"
        if fresh:
            if src == 7 or (op == isa.OP_MOV and hi == 7):
                return "autopull-race"
            if src == 5 and not sm.status_sel and tx_level == sm.status_n - 1:
                return "autopull-race"
    return None


def sideset_overlaps(sm, instr):
    """Does this OUT write pins (or directions) that its own side-set also writes?"""
    hi, ds = (instr >> 5) & 7, (instr >> 8) & 0x1F
    if hi not in (isa.OUT_PINS, isa.OUT_PINDIRS) or bool(sm.side_pindir) != (hi == isa.OUT_PINDIRS):
        return False
    bits = sm.sideset_count - 1 if sm.side_en else sm.sideset_count
    if bits <= 0 or (sm.side_en and not ds & 0x10):
        return False
    side = isa.rotl32((1 << bits) - 1, sm.sideset_base)
    out = isa.rotl32((1 << sm.out_count) - 1, sm.out_base)
    return bool(side & out)


# ------------------------------------------------------------ the Mimic side
def run_mimic(c):
    """Run one case on the reference model under the policy of run_pio.js."""
    m = Mimic()
    k = c["sm"]
    sm, fifo = m.sm[k], m.fifo[k]

    def w(addr, data):
        m.step(0, ("w", addr, data))
    w(R.IMEM_PTR, c["prog_base"])
    for word in c["prog"]:
        w(R.IMEM_DATA, word)
    w(R.sm_reg(k, R.SM_CLKDIV), 1 << 16)
    w(R.sm_reg(k, R.SM_EXECCTRL), c["execctrl"])
    w(R.sm_reg(k, R.SM_SHIFTCTRL), c["shiftctrl"])
    w(R.sm_reg(k, R.SM_PINCTRL), c["pinctrl"])
    w(R.sm_reg(k, R.SM_EXTCTRL), c["prog_base"])
    w(R.INPUT_SYNC_BYPASS, 0xFFFF)
    stream = c["stream"]
    si = pushed = 0
    for _ in range(c["preload"]):
        w(R.sm_reg(k, R.SM_TXF), stream[si])
        si += 1
        pushed += 1
    pads = c["pads0"]
    sched = dict(map(tuple, c["pad_sched"]))
    if c.get("start"):
        w(R.sm_reg(k, R.SM_INSTR), isa.encode(isa.OP_JMP, c["start"]))
        m.step(0)
    m.step(pads, ("w", R.CTRL, (1 << k) | (1 << (4 + k)) | (1 << (8 + k))))

    trace, ops, rx = [], [], []
    ops_now = []
    end = "limit"
    acted = fresh = False
    stuck = chain = 0
    bus = None
    for _ in range(200 * c["max_instr"] + 1000):
        if len(trace) >= c["max_instr"]:
            break
        tx_was_empty = fifo.tx_empty
        tx_level = len(fifo.tx)
        pre = (sm.autopull, sm.autopush, sm.osr_cnt, sm.isr_cnt)
        instr_next = sm.exec_instr if sm.exec_valid else m.imem[(sm.prog_base + sm.pc) % 64]
        will_eval = sm.delay == 0
        if will_eval:
            cls = known_difference(instr_next, sm, tx_level, fresh)
            if cls:
                end = "known:" + cls
                break
        did_push = bus is not None and bus[1] == R.sm_reg(k, R.SM_TXF)
        m.step(pads, bus)
        bus = None
        e = m.last[k]
        rx.extend(fifo.rx)
        fifo.rx.clear()
        if not e.evaluated:
            continue
        assert e.instr == instr_next
        op, arg = e.instr >> 13, e.instr & 0xFF
        is_pull = op == isa.OP_PUSHPULL and arg & 0x80 and not arg & 0x1F
        background = e.pop and not is_pull
        if e.stalled:
            stuck += 1
            if op in (isa.OP_OUT, isa.OP_PUSHPULL):
                assert op == isa.OP_OUT or is_pull, "RX FIFO can not be full here"
                if tx_was_empty and not did_push:
                    if op == isa.OP_OUT and arg >> 5 in (isa.OUT_PC, isa.OUT_EXEC):
                        end = "known:out-stall-pc"
                        break
                    if op == isa.OP_OUT and e.pins_mask | e.dirs_mask and \
                            sideset_overlaps(sm, e.instr):
                        end = "known:out-stall-sideset"
                        break
                    if si >= len(stream):
                        end = "starved"
                        break
                    bus = ("w", R.sm_reg(k, R.SM_TXF), stream[si])
                    si += 1
                    pushed += 1
            elif op in (isa.OP_WAIT, isa.OP_IRQ):
                if acted:
                    if stuck > 8:
                        end = "deadlock"
                        break
                else:
                    acted = True
                    stuck = 0
                    if op == isa.OP_IRQ:
                        flag, pol = 16 + isa.irq_index(arg & 0x1F, k), 0
                    else:
                        pol, src, idx = arg >> 7, (arg >> 5) & 3, arg & 0x1F
                        if src == isa.WAIT_IRQ:
                            flag = 16 + isa.irq_index(idx, k)
                        elif src == isa.WAIT_GPIO:
                            flag = idx
                        else:
                            flag = (idx + sm.in_base) & 31
                    if flag < 16:
                        pads = pads | (1 << flag) if pol else pads & ~(1 << flag)
                    elif flag < 24:
                        bus = ("w", R.IRQ_FORCE if pol else R.IRQ, 1 << (flag - 16))
                    else:
                        end = "deadlock"
                        break
            else:
                raise AssertionError(f"unexpected stall on {e.instr:04x}")
        else:
            ops_now.append(op if op != isa.OP_PUSHPULL else (8 if arg & 0x80 else 4))
            if op == isa.OP_OUT or is_pull:
                fresh = False
            if sm.exec_valid:
                chain += 1
                if chain > 40:
                    end = "known:exec-loop"
                    break
            else:
                chain = stuck = 0
                acted = False
                trace.append([sm.pc, sm.x, sm.y, sm.isr, sm.isr_cnt, sm.osr, sm.osr_cnt, pushed,
                              len(fifo.tx), fifo.tx[0] if fifo.tx else 0, m.irq,
                              m.pad_out & 0xFFFF, m.pad_oe & 0xFF, rx])
                ops.append(ops_now)
                rx, ops_now = [], []
                p = sched.get(len(trace) - 1)
                if p is not None:
                    pads = p
        if background:
            fresh = True
    else:
        end = "timeout"
    return {"end": end, "trace": trace, "ops": ops}


# -------------------------------------------------------------------- compare
BATCH = 1000

FIELDS = ("pc", "x", "y", "isr", "isr_cnt", "osr", "osr_cnt", "tx_consumed", "irq", "pins",
          "pindirs", "rx")


def normalise(t, autopull, thresh):
    """Fold the one timing freedom out of a snapshot: an empty OSR with autopull
    on and data waiting is the same stream position as a refilled one."""
    pc, x, y, isr, isr_cnt, osr, osr_cnt, pushed, tx_level, tx0, irq, pins, dirs, rx = t
    if autopull and osr_cnt >= thresh and tx_level:
        osr, osr_cnt, tx_level = tx0, 0, tx_level - 1
    return (pc, x, y, isr, isr_cnt, osr, osr_cnt, pushed - tx_level, irq, pins, dirs, tuple(rx))


def compare(c, mim, js):
    """Returns (number of instructions compared, error text or None)."""
    autopull = bool(c["shiftctrl"] >> 17 & 1)
    thresh = (c["shiftctrl"] >> 25 & 31) or 32
    cut = mim["end"].startswith("known:")
    n = len(mim["trace"])
    if len(js["trace"]) < n or (not cut and len(js["trace"]) != n):
        if not (not cut and js["end"] == "exec-loop"):
            return 0, (f"trace length: mimic {n} ({mim['end']}), rp2040js {len(js['trace'])} "
                       f"({js['end']})")
        n = min(n, len(js["trace"]))
    for i in range(n):
        a = normalise(mim["trace"][i], autopull, thresh)
        b = normalise(js["trace"][i], autopull, thresh)
        if a != b:
            diff = ", ".join(f"{f}: mimic {u!r} rp2040js {v!r}"
                             for f, u, v in zip(FIELDS, a, b) if u != v)
            return i, f"after instruction {i}: {diff}"
    if not cut and js["end"] not in (mim["end"], "exec-loop"):
        return n, f"end of run: mimic {mim['end']}, rp2040js {js['end']}"
    return n, None


def describe(c, mim, js, upto):
    lines = [f"  sm {c['sm']} execctrl {c['execctrl']:#010x} shiftctrl {c['shiftctrl']:#010x} "
             f"pinctrl {c['pinctrl']:#010x} preload {c['preload']} pads {c['pads0']:#06x}"]
    for a, w in enumerate(c["prog"]):
        lines.append(f"    {a:2d}: {w:04x}  {isa.disassemble(w)}")
    for i in range(max(0, upto - 4), min(upto + 1, len(mim["trace"]), len(js["trace"]))):
        lines.append(f"  [{i}] mimic    {mim['trace'][i]}")
        lines.append(f"  [{i}] rp2040js {js['trace'][i]}")
    return "\n".join(lines)


def run_oracle(cases):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(cases, f)
    try:
        out = subprocess.run(["node", os.path.join(HERE, "run_pio.js"), f.name],
                             check=True, capture_output=True, text=True).stdout
    finally:
        os.unlink(f.name)
    return {r["id"]: r for r in json.loads(out)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cases", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--instr", type=int, default=200, help="instructions per case")
    ap.add_argument("--show", type=int, default=3, help="mismatches to print in full")
    ap.add_argument("--examples", metavar="DIR",
                    help="use the programs in the .pio files under DIR instead of random ones")
    args = ap.parse_args(argv)
    programs = example_programs(args.examples) if args.examples else None

    r = random.Random(args.seed)
    ends = collections.Counter()
    opcount = collections.Counter()
    compared = out32 = exec16 = 0
    failures = []
    for first in range(0, args.cases, BATCH):         # batches keep memory bounded
        ids = range(first, min(first + BATCH, args.cases))
        if programs:
            cases = [gen_example_case(r, i, programs[i % len(programs)][1], args.instr)
                     for i in ids]
        else:
            cases = [gen_case(r, i, args.instr) for i in ids]
        oracle = run_oracle(cases)
        for c in cases:
            mim, js = run_mimic(c), oracle[c["id"]]
            n, err = compare(c, mim, js)
            compared += n
            out32 += js["out32"]
            exec16 += js["exec16"]
            ends[mim["end"]] += 1
            for ops in mim["ops"][:n]:
                opcount.update(ops)
            if err and len(failures) < 50:
                failures.append((c, mim, js, n, err))
            elif err:
                failures.append((c, None, None, n, err))

    names = {0: "jmp", 1: "wait", 2: "in", 3: "out", 4: "push", 5: "mov", 6: "irq", 7: "set",
             8: "pull"}
    if programs:
        print(f"programs: {len(programs)} from {len({n for n, _ in programs})} files under "
              f"{args.examples}")
    print(f"cases: {args.cases}   instructions compared: {compared}   mismatching cases: "
          f"{len(failures)}")
    print("instructions compared, by kind: "
          + "  ".join(f"{names[k]} {opcount[k]}" for k in sorted(names)))
    print("how runs ended:")
    for k, v in ends.most_common():
        print(f"  {v:6d}  {k}")
    print(f"corrections applied to rp2040js: out32 {out32}, exec16 {exec16}")
    for c, mim, js, n, err in failures[:args.show]:
        print(f"\nMISMATCH case {c['id']} (seed {args.seed}): {err}")
        print(describe(c, mim, js, n))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
