# SPDX-License-Identifier: Apache-2.0
"""Optional loopback test. The emitted RP2040 file actively drives one isolated GPIO."""
import argparse
from contextlib import redirect_stdout
from inspect import getsource
from io import StringIO
from pathlib import Path
import re

import on_pico as P
from on_pico import (
    CLK0, CMD0, CTRL, DIR, FLEVEL, MEM, PC0, PINS0, PUSH, RX0, SET, SHIFT0,
    fresh, mapping, run_groups,
)
from check_pico import Model, check_log


def samples(bus, record, gpio):
    w, r = bus.write, bus.read
    for repeat in range(3):
        for div in (1, 2, 4):
            for bypass in (0, 1):
                for first, final in ((0, 0), (1, 1), (0, 1), (1, 0)):
                    # Settle the initial level, then take a baseline sample,
                    # update the pin, read at each of the six following ticks.
                    w(CTRL, 0x10)
                    w(0x38, bypass << gpio)
                    w(CLK0, div << 16)
                    w(SHIFT0, 0)
                    w(PINS0, mapping(small=1, at=gpio) | (gpio << 15))
                    w(CMD0, SET | first)
                    w(CMD0, DIR | 1)
                    words = (0x4001, SET | final) + (0x4001,) * 6 + (PUSH, 9)
                    for i, word in enumerate(words):
                        w(MEM + 4 * i, word)
                    w(CMD0, 0)
                    w(CTRL, 0x101)
                    bus.pause()
                    w(CTRL, 0)
                    state = (r(PC0) << 24) | ((r(FLEVEL) & 255) << 16)
                    data = r(RX0) if (state >> 16) & 0xf0 else 0xffff
                    record("r%d-d%d-b%d-%d%d" % (repeat, div, bypass, first, final),
                           state | (data & 0xffff))


def probe(mem32, board, sleep_us, gpio):
    if "RP2040" not in board.upper() or not 2 <= gpio <= 7:
        raise RuntimeError("only an isolated GPIO 2 through 7 on RP2040")
    ctrl = 0x40014004 + gpio * 8
    old = mem32[ctrl] & 0xffffffff
    pads = mem32[0x4001c004 + gpio * 4]
    if old not in (5, 31) or mem32[0xd0000020] & (1 << gpio) or pads & 0xc0 != 0x40:
        raise RuntimeError("GPIO in use, overridden, output disabled or input disabled")

    def measure(bus, record):
        saved = bus.read(0x38)
        try:
            fresh(bus)
            mem32[ctrl] = 6   # select PIO0 after clearing its output enables
            samples(bus, record, gpio)
        finally:
            mem32[ctrl] = old
            bus.write(0x38, saved)

    run_groups(mem32, board, sleep_us, (measure,), "D3F%d" % gpio, 10)


def emit(gpio):
    source = [f"# Drives GPIO {gpio}. Use only on an unconnected RP2040 with that header pin free."]
    source += [f"{name} = {value}" for name, value in vars(P).items() if name.isupper()]
    source += [getsource(fn) for fn in (mapping, fresh, samples, run_groups, probe)]
    source += ['if __name__ == "__main__":', "    import machine, os, time",
               f"    probe(machine.mem32, os.uname().machine, time.sleep_us, {gpio})"]
    return "\n".join(source) + "\n"


def predictions(bypass_delay, sync_delay):
    rows = {}
    for repeat in range(3):
        for div in (1, 2, 4):
            for bypass, delay in enumerate((sync_delay, bypass_delay)):
                n = (delay + div - 1) // div
                rising = (1 << (7 - n)) - 1
                for levels, bits in (("00", 0), ("11", 127), ("01", rising), ("10", 127 ^ rising)):
                    rows[f"r{repeat}-d{div}-b{bypass}-{levels}"] = 0x09100000 | bits
    return rows


def classify(text):
    if not re.match(r"D3F[2-7] RP2040 1\r?\n", text):
        raise ValueError("missing board or GPIO")
    tag = text[:4]
    return (check_log(text, predictions(2, 4), tag), check_log(text, predictions(1, 3), tag))


def rehearse():
    from mimic import regs as R
    port = Model()
    port.addr[0x38] = R.INPUT_SYNC_BYPASS
    port.sim.bus.write(R.SYSCFG, 1 << R.SYSCFG_LOOPBACK_LSB)
    gpio = 2
    ctrl = 0x40014004 + 8 * gpio

    class Memory:
        fixed = {0x50200044: 0x200404, 0xd0000020: 0, 0x4001c004 + gpio * 4: 0x56}
        fixed.update({0x40014004 + 8 * i: 31 for i in range(30)})
        fixed.update({0x50200000 + off: 0 for off in (0x12c, 0x130, 0x138, 0x13c)})

        def __getitem__(self, address):
            if address in self.fixed:
                return self.fixed[address]
            return port.read(address - 0x50200000)

        def __setitem__(self, address, value):
            if address == ctrl:
                assert value == 31 or (value == 6 and not port.read(P.OE))
                self.fixed[address] = value
            else:
                port.write(address - 0x50200000, value)

    ns = {"__name__": "board"}
    exec(emit(gpio), ns)
    memory = Memory()
    output = StringIO()
    with redirect_stdout(output):
        ns["probe"](memory, "RP2040", lambda us: port.pause(), gpio)
    assert memory[ctrl] == 31 and port.read(P.OE) == port.read(CTRL) == port.read(0x38) == 0
    return output.getvalue(), port.sim.model.cycle


def test_generated():
    import pytest
    data, _ = rehearse()
    reference, design = classify(data)
    assert design == {} and len(reference) == 12
    with pytest.raises(ValueError):
        classify(data.replace("r1-d1-b1-01", "r1-d1-b1-10"))
    for old, oe, pad in ((6, 0, 0x56), (5, 4, 0x56), (31, 0, 0x16), (31, 0, 0xd6)):
        # A refused probe must never reach the PIO setup.
        mem = {0x40014014: old, 0x4001c00c: pad, 0xd0000020: oe}
        with pytest.raises(RuntimeError, match="GPIO in use"):
            probe(mem, "RP2040", None, 2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--emit", type=int, choices=range(2, 8), metavar="ISOLATED_GPIO")
    mode.add_argument("--model", action="store_true")
    mode.add_argument("--read", type=Path)
    args = parser.parse_args()
    if args.emit:
        print(emit(args.emit), end="")
        raise SystemExit
    if args.read:
        readings = args.read.read_text()
        print("72 observations on GPIO", readings[3:4])
    else:
        readings, clocks = rehearse()
        print(f"72 loopback trials, {clocks} model clocks, no Pico")
    reference, design = classify(readings)
    for name, diff in (("RP2040 2/4", reference), ("default path 1/3", design)):
        print(f"{name} differs on {len(diff)} rows")
    differences = reference if args.read else design
    for key, (expected, got) in differences.items():
        print(f"{key:20s} predicted {expected:08x} observed {got:08x}")
    if differences:
        raise SystemExit(1)
