# SPDX-License-Identifier: Apache-2.0
"""Replay one writer-port tape against original RTL cones and deliberate mistakes."""
import hashlib
import subprocess

from extract import HERE, require
from faults import FAULTS

FIELDS = "meta core_n raw_out raw_oe inv_out inv_oe core_out core_oe irq_pin irq uio_out uio_oe uo_out".split()


def matrix(k, width):
    """Exercise every contender mask with opposite winner values on the next pass."""
    masks = [0] * 4
    values = [0] * 4
    for bit in range(width):
        team = (bit + k if width == 16 else 2*bit + 5*k + 3) % 16
        selected = (bit ^ team ^ (k >> 4)) & 1
        for sm in range(4):
            masks[sm] |= ((team >> sm) & 1) << bit
            values[sm] |= (selected ^ (sm != team.bit_length()-1)) << bit
    return masks, values


def rows():
    # Only pins 0..15 and directions 0..7 may reach their corresponding registers.
    # The other bits deliberately carry unrelated, nonzero data.
    full, none = [0xffff]*4, [0]*4
    sets = [(name, full, full, full, full) for name in ("reset", "release1", "release2")]
    for name, bg, enable, top in [
        ("overlay", 0xa5, 0x53, True),
        ("hidden",  0xf0, 0xff, True),
        ("handoff", 0x0f, 0x33, False),
    ]:
        sets.append((name, [0xffff, 0, 0, 255*top], [0x7400 | bg, 255, 255, 0x5a],
                     [0, 255, 255*top, 0], [255, enable, 0xac, 255]))
    sets.extend([("hold", none, full, none, full),
                 ("all_zero", full, [255, 255, 255, 0], full, [255, 255, 255, 0]),
                 ("quad", none, full, none, full)])
    sets.extend((f"set{k}", *matrix(k, 16), *matrix(k, 8)) for k in range(32))
    sets.extend([("hold_inv", none, full, none, full), ("reset_again", full, full, full, full)])
    writes = {3: (12, 10), 6: (11, 1), 9: (12, 8), 12: (17, 0x558a), 15: (18, 0x9c)}
    addr = data = 0
    for t, (name, pm, pv, dm, dv) in enumerate(sets):
        def pack(group, width, salt):
            mask = (1 << width)-1
            return sum(((v & mask) | (((t + 5*sm + salt)*0x9e3779b1) & ~mask & 0xffffffff))
                       << (32*sm) for sm, v in enumerate(group))

        addr, data = writes.get(t, (addr, data))
        yield (name, (int(not name.startswith("reset")), int(t in writes), addr, data,
                      pack(pm, 16, 1), pack(pv, 16, 3), pack(dm, 8, 2), pack(dv, 8, 4),
                      int(t >= 3 and t % 2 == 1), int(t == 8 or t % 11 == 10), (t+3) % 8))


def predict(tape):
    meta = active = levels = enables = inv = oe_inv = irq_pin = irq = 0
    coverage = [set() for _ in range(24)]

    def update(old, mask, value, width):
        result = 0
        for pin in range(width):
            shift = [pin + sm*32 for sm in range(4)]
            eligible = [i for i, j in enumerate(shift) if mask >> j & 1]
            b = (value >> shift[max(eligible)] if eligible else old >> pin) & 1
            result |= b << pin
            if eligible:
                key = (sum(1 << i for i in eligible), b)
            else:
                key = (0, None)
            coverage[pin + (16 if width == 8 else 0)].add(key)
        return result

    for name, (reset_n, setup, addr, data, pm, pv, dm, dv, miso, quad, dq) in tape:
        if not reset_n or not active:
            levels = enables = inv = oe_inv = irq_pin = irq = 0
        else:
            levels = update(levels, pm, pv, 16)
            enables = update(enables, dm, dv, 8)
            if setup:
                if addr == 17:
                    inv = data & 0xffff
                elif addr == 18:
                    oe_inv = data & 255
                elif addr == 12:
                    irq_pin = (data >> 1) & 1
                elif addr == 11:
                    # RX empty indications are all zero on this tape.
                    irq = data & 1
        meta, active = reset_n, reset_n & meta
        pins, drivers = levels ^ inv, enables ^ oe_inv
        out = ((pins >> 8) & 0xf7) | (miso << 3)
        if irq_pin:
            out = (out & ~4) | (irq << 2)
        if quad:
            out = (out & ~7) | dq
        yield (meta, active, levels, enables, inv, oe_inv, pins, drivers, irq_pin, irq,
               pins & 255, drivers, out)
    require(all(len(s) == 31 for s in coverage), "Missing writer set or winner polarity")


def encode(row):
    n = 0
    for x, size in zip(row, [1, 1, 7, 32, 128, 128, 128, 128, 1, 1, 3], strict=True):
        require(0 <= x < (1 << size), "Bad record field")
        n = (n << size) | x
    return f"{n:0140x}\n"


def verify(work, other, kind):
    edited = kind == "edited"
    last = len(FAULTS) if edited else 0
    tape = list(rows())
    want = list(predict(tape))
    stimulus = "".join(encode(r) for _, r in tape)
    (work / "inputs.hex").write_text(stimulus)
    defs = [f"-DCOUNT={len(tape)}", f"-DLAST={last}", f"-DOTHER={other}"]
    if edited:
        defs.append("-DEDITED")
    subprocess.run(["iverilog", "-g2012", *defs, "-s", "replay", "-o", "sim",
                    "dut.v", HERE / "replay.sv"], cwd=work, check=True)
    log = subprocess.check_output(["vvp", "sim"], cwd=work, text=True)
    (work / "observed.txt").write_text(log)
    lines = [s.split()[1:] for s in log.splitlines() if s.startswith("sample ")]
    require(len(lines) == len(tape) * (last+1), "Missing samples")
    failures = {}
    for tc in range(last+1):
        label = "reset_high" if kind == "reset" else FAULTS[tc-1][0] if tc else "clean"
        first = None
        for i, expected in enumerate(want):
            code, index, *values = lines[tc*len(want)+i]
            require((int(code), int(index)) == (tc, i), "Out-of-order sample")
            for signal, value, exp in zip(FIELDS, values, expected, strict=True):
                got = int(value, 16)  # reject unknowns on every bit of every output
                if got != exp and first is None:
                    first = [i, tape[i][0], signal, exp, got]
        if label == "clean":
            require(first is None, f"Unexpected mismatch {first}")
        else:
            require(first is not None, f"Surviving edit {label}")
            failures[label] = first
    return hashlib.sha256(stimulus.encode()).hexdigest(), failures
