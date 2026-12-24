# SPDX-License-Identifier: Apache-2.0
"""D3Y. Generate a separate, unmeasured RP2040 probe or compare its results."""
import argparse
from inspect import getsource
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import on_pico as P
from on_pico import (
    CMD0, CMD1, CTRL, DEFAULT, DIR, EXEC0, EXEC1, FORCE, INLINE, IRQ,
    NOP, OPTIONAL, PC0, PC1, PINS0, PINS1, SET, STICKY,
    fresh, mapping, pins, program, run_groups, shift,
)
from check_pico import check_log


def irq_side(b, record):
    w, r = b.write, b.read

    def snapshot(label):
        a, d = r(PC0), r(PC1)
        if a > 7 or d > 15:
            raise RuntimeError("unexpected PC")
        value = (a << 28) | (d << 24) | ((r(IRQ) & 255) << 16) | pins(b)
        for _ in range(7):
            if pins(b) != value & 65535:
                value |= 1 << 31
        record(label, value)

    for plane, dirs, lower in (("levels", 0, SET), ("dirs", 1, DIR)):
        for name, word in (("wait", 0x38c4), ("set", 0xd804), ("irqwait", 0xd824)):
            tag = plane + "-" + name + "-"
            for auto in (0, 1):
                fresh(b)
                w(PINS0, mapping(small=1))
                w(PINS1, mapping(side=2))
                w(EXEC1, DEFAULT | OPTIONAL | (dirs << 29))
                if auto:
                    # Only SM0 releases SM1. No host action after launch.
                    release = 0xc004 if name == "wait" else 0xc044
                    program(b, (NOP | 0x400, lower, release, 3, word, 5), 0, 4)
                    w(CTRL, 0x303)
                    b.pause()
                    snapshot(tag + "auto")
                else:
                    w(EXEC0, 0)     # repeat the low write at 0
                    program(b, (lower, word, 2))
                    w(CTRL, 0x302)  # SM1 only
                    b.pause()
                    snapshot(tag + "first")
                    w(CTRL, 0x303)  # competing continuous low writer
                    b.pause()
                    snapshot(tag + "both")
                    w(CTRL, 2)
                    w(FORCE if name == "wait" else IRQ, 16)
                    b.pause()
                    snapshot(tag + "released")


def movements(b, record):
    w = b.write
    # Set a sticky 3 first. A suppressed write can release it while
    # leaving the output unchanged. A later lower writer distinguishes
    # that case from a no-op.
    for name, op, value, bit in (
        ("plain", 0xa007, 6, 2), ("plain-low", 0xa007, 2, 2),
        ("invert", 0xa00f, 1, 2), ("invert-low", 0xa00f, 5, 2),
        ("reverse", 0xa017, 0x60000000, 2), ("reverse-low", 0xa017, 0x40000004, 2),
        ("rev31", 0xa017, 0x40000001, 31), ("rev31-low", 0xa017, 0xc0000000, 31),
        ("pindirs", 0xa067, 6, 2), ("pindirs-low", 0xa067, 2, 2),
    ):
        fresh(b)
        seed = DIR if op == 0xa067 else SET
        w(EXEC1, DEFAULT | STICKY | INLINE | (bit << 19))
        w(CMD1, seed | 3)
        shift(b, value, op)
        record(name + "-write", pins(b))
        w(CMD0, seed | 1)
        record(name + "-lower", pins(b))


def widths(b, record):
    # Only the block's output latch. No physical GPIO changes.
    w = b.write
    fresh(b)
    for n in (5, 6, 7):
        for opt in (0, 1):
            for previous in (0, 255):
                for field in (0, 16, 21, 31):
                    w(PINS1, mapping(8))
                    w(EXEC1, DEFAULT)
                    w(CMD1, 0xa00b if previous else 0xa003)
                    w(EXEC1, DEFAULT | (opt << 30))
                    w(PINS1, mapping(side=n))
                    w(CMD1, NOP | (field << 8))
                    record("side-%d-%d-%02x-%02x" % (n, opt, previous, field), pins(b))


def probe(mem32, board, sleep_us):
    run_groups(mem32, board, sleep_us, (irq_side, movements, widths), "D3Y", 6)


def emit():
    rows = ["# Spare idle PIO0 only. Overwrites SM0, SM1, slots 0 through 5. No assigned GPIO."]
    rows += [f"{k} = {v}" for k, v in vars(P).items() if k.isupper()]
    rows += [getsource(fn) for fn in (mapping, fresh, pins, program, shift, run_groups,
                                     irq_side, movements, widths, probe)]
    rows += ['if __name__ == "__main__":', "    import machine, os, time",
             "    probe(machine.mem32, os.uname().machine, time.sleep_us)"]
    return "\n".join(rows) + "\n"


def predicted(mode="E1", width="clip"):
    # Fixed hypotheses, independent of the staged software and RTL.
    if mode not in ("C2", "E1", "E1-extension"):
        raise ValueError("unknown chip mode")
    if width not in ("clip", "shift", "fill", "ones"):
        raise ValueError("unknown width rule")
    old = mode == "C2"
    rows = {}
    for plane, high in (("levels", 1), ("dirs", 256)):
        for name in ("wait", "set", "irqwait"):
            tag = plane + "-" + name + "-"
            repeated = name == "wait" or (old and name == "irqwait")
            pc = 1 if repeated else 2
            start = (pc << 24) | (0 if name == "wait" else 16 << 16)
            held = high if repeated else 0
            rows[tag + "first"] = start | high
            rows[tag + "both"] = start | held
            rows[tag + "released"] = 0x02000000 | held
            rows[tag + "auto"] = 0x35000000 | held
    for name in ("plain", "invert", "reverse", "rev31", "pindirs"):
        for low in (False, True):
            tag = name + ("-low" if low else "")
            if name == "pindirs":
                a = b = 0x300 if mode == "E1" else 0x200
            elif low and not old:
                a, b = 3, 1
            else:
                a = b = 3 if low and name == "rev31" else 2
            rows[tag + "-write"] = a
            rows[tag + "-lower"] = b
    for n in (5, 6, 7):
        for opt in (0, 1):
            mask = (1 << (5 - opt)) - 1
            pos = 0 if width == "clip" else n - 5
            written = mask << pos
            if width in ("fill", "ones"):
                written |= (1 << pos) - 1
            for previous in (0, 255):
                for field in (0, 16, 21, 31):
                    value = previous
                    if not opt or field & 16:
                        value = (value & ~written) | ((field & mask) << pos)
                        if width == "ones":
                            value |= (1 << pos) - 1
                    rows[f"side-{n}-{opt}-{previous:02x}-{field:02x}"] = value
    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--emit", action="store_true")
    mode.add_argument("--read", type=Path)
    args = cli.parse_args()
    if args.emit:
        print(emit(), end="")
    else:
        data = args.read.read_text()
        for chip in ("C2", "E1", "E1-extension"):
            for rule in ("clip", "shift", "fill", "ones"):
                diff = check_log(data, predicted(chip, rule), "D3Y")
                print(chip, rule, len(diff), "of 92 rows different")
        diff = check_log(data, predicted(), "D3Y")
        for key, (expected, value) in diff.items():
            print(f"{key} E1 {expected:08x} Pico {value:08x}")
        raise SystemExit(int(bool(diff)))
