# SPDX-License-Identifier: Apache-2.0
"""Generate a stand-alone MicroPython line probe or check its transition log."""
import argparse
from contextlib import redirect_stdout
from hashlib import sha256
from inspect import getsource
from io import StringIO
import json
from pathlib import Path
import re


# These two functions run on the board. The generator appends their inputs.
def capture(mem, images, tag, divider, polls):
    base = 0x50200000

    def idle():
        mem[base] = 0xf0                      # stop and restart all four
        for m in range(4):
            sm = base + 0xc8 + 24 * m
            mem[sm] = 1 << 16
            mem[sm + 4] = 0x1f000
            mem[sm + 8] = 0x800c0000
            mem[sm + 8] = 0xc0000
            mem[sm + 20] = 5 << 26
        mem[base + 0xdc] = 32 << 20
        mem[base + 0xd8] = 0xa003             # mov pins, null
        mem[base + 0xd8] = 0xa0e3             # mov osr, null
        mem[base + 0xd8] = 0x6080             # out pindirs, 32
        mem[base + 0xdc] = 5 << 26
        mem[base + 0x30] = 255
        mem[base + 8] = 0x0f0f0f0f

    print("D3V RP2040 1 " + tag)
    try:
        for mode, words, config in images:
            idle()
            mem[base + 0xdc] = 8 << 20
            mem[base + 0xd8] = 0xa0eb         # mov osr, !null
            mem[base + 0xd8] = 0x6088         # out pindirs, 8
            mem[base] = 0xf0                  # restore empty OSR count
            for i, word in enumerate(words):
                mem[base + 0x48 + 4 * i] = word
            for m, (execution, shift, pins, pc, data) in enumerate(config):
                sm = base + 0xc8 + 24 * m
                mem[sm] = divider << 16
                mem[sm + 4] = execution
                mem[sm + 8] = shift
                mem[sm + 20] = pins
                mem[sm + 16] = pc              # unconditional jump
                for word in data:
                    mem[base + 0x10 + 4 * m] = word

            # Preallocate before launch. Record transitions on the internal
            # latches, including the timing clock. Print only after stopping.
            samples = [0] * 96
            previous = -1
            count = 0
            mem[base] = 0xf0f
            for _ in range(polls):
                level = mem[0x5020003c] & 0xffff
                if previous != level and (count or level & 0x700):
                    samples[count] = ((mem[0x50200040] & 255) << 16) | level
                    previous = level
                    count += 1
                    if count == len(samples):
                        break
            mem[base] = 0
            pcs = 0
            for m in range(4):
                pcs |= (mem[base + 0xd4 + 24 * m] & 31) << (8 * m)
            print("D3V %s %08x %08x %02x %08x %s" % (
                mode, mem[base + 8] & 0xffffffff, mem[base + 12] & 0xffffffff,
                mem[base + 0x30] & 255, pcs, "".join("%06x" % v for v in samples[:count])))
    finally:
        idle()
        for i in range(len(images[0][1])):
            mem[base + 0x48 + 4 * i] = 0
    print("D3V END 4")


def board(images, tag):
    import machine
    import os

    if "RP2040" not in os.uname().machine.upper():
        raise RuntimeError("RP2040 only")
    mem = machine.mem32
    if mem[0x50200044] != 0x200404 or mem[0x50200000] & 15:
        raise RuntimeError("need an unused PIO0 on a fresh boot")
    for reg in (0x0c, 0x30, 0x40, 0x12c, 0x130, 0x138, 0x13c):
        if mem[0x50200000 + reg]:
            raise RuntimeError("PIO0 occupied")
    for m in range(4):
        if mem[0x502000cc + 24 * m] & 0x80020000:
            raise RuntimeError("pending PIO0 instruction or sticky output")
    for gpio in range(30):
        if mem[0x40014004 + 8 * gpio] & 31 == 6:
            raise RuntimeError("a GPIO is assigned to PIO0")
    capture(mem, images, tag, 62500, 120000)


# Host only. Extract inputs from the actual upload without running a model.
def inputs(variant=0, sdk=False):
    from mimic import regs as R
    from mimic.host import Host
    from scanline import arm, programs

    class Writes:
        def __init__(self):
            self.values = {}

        def write(self, addr, value):
            self.values.setdefault(addr, []).append(value)

    images = []
    offset = len(list(programs("scanvideo").values())[variant].instructions)
    for mode in ("control", "sticky", "inline", "both"):
        bus = Writes()
        arm(Host(bus), variant, mode, sdk=sdk)
        words = bus.values[R.IMEM_DATA]
        assert len(words) == offset + 6 <= 32
        # Timing shares the real instruction RAM with the colour program.
        # Relocate only the timing program's one absolute JMP and its wrap.
        for i in range(offset, len(words)):
            if words[i] >> 13 == 0:
                assert (words[i] & 31) < 6
                words[i] += offset
        cfg = []
        for sm in range(4):
            def values(reg):
                return bus.values[R.sm_reg(sm, reg)]

            ctrl = values(R.SM_EXECCTRL)[-1]
            pc = values(R.SM_INSTR)[-1]
            if mode == "control":
                ctrl &= ~0xfe0000               # no block-wide switch on a Pico
            if sm == 3:
                ctrl += (offset << 12) + (offset << 7)
                pc += offset
            assert 0 <= pc < len(words)
            cfg.append((ctrl, values(R.SM_SHIFTCTRL)[-1], values(R.SM_PINCTRL)[-1], pc, values(R.SM_TXF)))
        images.append((mode, words, cfg))
    return images, sha256(json.dumps(images, separators=(",", ":")).encode()).hexdigest()


def emit(images, tag):
    return ("# Locally assembled SDK programs. Requires a freshly booted, idle RP2040 PIO0.\n"
            "# Replaces PIO0 state and the first %d instruction slots. No GPIO mux changes.\n"
            % len(images[0][1]) + getsource(capture) + "\n" + getsource(board)
            + "\nboard(%r, %r)\n" % (images, tag))


def check(data, images, tag, sdk=False):
    from scanline import check_trace, wave

    lines = data.splitlines()
    if len(lines) != 6 or lines[0] != "D3V RP2040 1 " + tag or lines[-1] != "D3V END 4":
        raise ValueError("wrong image, board, version or incomplete capture")
    results = {}
    for row, (mode, words, _) in zip(lines[1:-1], images):
        match = re.fullmatch(rf"D3V {mode} ([0-9a-f]{{8}}) ([0-9a-f]{{8}}) ([0-9a-f]{{2}}) "
                             r"([0-9a-f]{8}) ([0-9a-f]*)", row)
        if not match:
            raise ValueError(f"malformed or misordered {mode} row")
        flags, levels, irq, pcs, packed = match.groups()
        values = [int(packed[i:i + 6], 16) for i in range(0, len(packed), 6)]
        if len(packed) != 72 * 6:
            raise ValueError(f"{mode} needs 72 changes, saw {len(values)}. Check for missed samples.")
        predicted = [0xff0000 | level for level in wave(mode, sdk=sdk)]
        predicted.append(predicted[-1] | 0x4000)
        for i, (got, want) in enumerate(zip(values, predicted), 1):
            if got != want:
                raise ValueError(f"{mode} change {i} predicted {want:06x} observed {got:06x}")
        expected_pcs = ((len(words) - 5) << 24) | 0x010101
        result = check_trace([v & 65535 for v in values], [v >> 16 for v in values], mode, sdk=sdk)
        if tuple(int(x, 16) for x in (flags, levels, irq, pcs)) != (1 << 27, 0, 0, expected_pcs):
            raise ValueError(f"{mode} final state {flags} {levels} {irq} {pcs}")
        results[mode] = result.hex()
    return results


def test_relocated_lines():
    from check_pico import Model
    import pytest

    class Port:
        def __init__(self):
            self.chip = Model()

        def __getitem__(self, address):
            return self.chip.read(address - 0x50200000)

        def __setitem__(self, address, data):
            self.chip.write(address - 0x50200000, data)

    for variant, sdk in ((0, False), (1, False), (0, True)):
        images, tag = inputs(variant, sdk)
        out = StringIO()
        with redirect_stdout(out):
            capture(Port(), images, tag, 8, 800)
        rows = out.getvalue()
        assert check(rows, images, tag, sdk)["both"] == "a2a203707070a5a571710b0c0d"
        for bad in (rows[:-3], rows.replace(tag, "0" * 64), rows.replace("ff0200", "", 1),
                    rows.replace("ff0200", "fe0200", 1)):
            with pytest.raises(ValueError):
                check(bad, images, tag, sdk)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, nargs="?")
    parser.add_argument("--variant", type=int, choices=(0, 1), default=0)
    parser.add_argument("--sdk", action="store_true", help="use the SDK image at xscale 1")
    args = parser.parse_args()
    if args.sdk and args.variant:
        parser.error("--sdk requires variant 0")
    images, tag = inputs(args.variant, args.sdk)
    if args.capture:
        print(json.dumps(check(args.capture.read_text(), images, tag, args.sdk)))
    else:
        print(emit(images, tag), end="")
