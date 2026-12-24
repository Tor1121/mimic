# SPDX-License-Identifier: Apache-2.0
"""Generate and check an independent board test of IRQ ties and uncommon encodings."""
import argparse
from inspect import getsource
from pathlib import Path

import on_pico as P
from on_pico import (
    CLK0, CMD0, CMD1, CTRL, DEFAULT, EXEC0, EXEC1, FLEVEL, FORCE, IRQ, MEM, NOP,
    OPTIONAL, OUT, PC0, PINS0, PINS1, PUSH, PUTDIR, RIGHT, RX1, SET, SHIFT1,
    TX1, fresh, mapping, pins, run_groups,
)
from check_pico import Model, check_log, compare, run_stopped


def stopped(b, record):
    w, r = b.write, b.read
    fresh(b)
    # Base 6 makes a 31-bit window miss bit 5 on both observed bytes.
    for n in range(64):
        w(PINS1, mapping(32))
        w(CMD1, 0xa003)        # mov pins, null
        w(CMD1, 0xa0e3)        # mov osr, null
        w(CMD1, PUTDIR)
        w(PINS1, mapping(n, 6))
        w(CMD1, 0xa00b)        # mov pins, !null
        w(CMD1, 0xa0eb)        # mov osr, !null
        w(CMD1, PUTDIR)
        record("out-%02d" % n, pins(b))

    for n in range(8):
        result = 0
        for config, extra, command in (
            (mapping(small=n), 0, SET),
            (mapping(side=n), 0, NOP),
            (mapping(side=n), OPTIONAL, NOP | 0x1000),
        ):
            w(PINS1, mapping(8))
            w(CMD1, 0xa00b)
            w(EXEC1, DEFAULT | extra)
            w(PINS1, config)
            w(CMD1, command)
            result = (result << 8) | (r(OUT) & 255)
        record("small-%d" % n, result)

    fresh(b)
    for i in range(32):
        w(CTRL, 0x20)
        w(IRQ, 255)
        w(CMD1, 0xc000 | i)    # IRQ SET, including index bits 3 and 4
        raised = r(IRQ) & 255
        w(FORCE, 255)
        w(CMD1, 0x20c0 | i)    # WAIT 1 IRQ should consume one flag
        record("index-%02d" % i, ((r(EXEC1) >> 31) << 16) | ((r(IRQ) & 255) << 8) | raised)

    fresh(b)
    w(PINS1, 30 << 15)
    w(SHIFT1, 0)
    w(CMD1, 0x4002)            # in pins, 2
    w(CMD1, PUSH)
    record("in-30-31", r(RX1))
    for gpio in (30, 31):
        for pol in (0, 1):
            w(CTRL, 0x20)
            w(CMD1, 0x2000 | (pol << 7) | gpio)
            record("gpio-%d-%d" % (gpio, pol), r(EXEC1) >> 31)

    fresh(b)
    # Put the valid index last. Even an emulator without join flushes
    # should now see empty queues at the start of every observation.
    for k in range(1, 33):
        i = k & 31
        w(TX1, 0x31)
        w(CMD1, 0xa0e3)
        w(CMD1, 0x8080 | i)
        w(CMD1, 0xa0c7)        # mov isr, osr
        w(CMD1, PUSH)
        levels = (r(FLEVEL) >> 8) & 255
        value = r(RX1)
        w(CMD1, 0x8080)        # discard any unconsumed input
        w(CMD1, PUSH | i)
        record("fifo-%02d" % i, (levels << 16) | (r(FLEVEL) & 0xff00) | (value & 255))
        w(SHIFT1, RIGHT | (1 << 31))
        w(SHIFT1, RIGHT)


def races(b, record):
    w, r = b.write, b.read
    fresh(b)
    for sm in range(4):
        w(CLK0 + sm * 24, 1 << 16)
        w(CLK0 + sm * 24 + 4, DEFAULT)
        w(PINS0 + sm * 24, 5 << 26)
    # Eight independent flags, then park each PC. Each pair has its
    # dividers reset and machines enabled by a single CTRL write.
    for name, a, d, seeds in (
        ("set", 0xc000, NOP, (0,)), ("clear", NOP, 0xc040, (255,)),
        ("wait", NOP, 0x20c0, (255,)), ("tie", 0xc000, 0xc040, (0, 255)),
        ("consume", 0xc000, 0x20c0, (0, 255)),
    ):
        for base, opcode in ((0, a), (9, d)):
            for i in range(8):
                w(MEM + 4 * (base + i), opcode if opcode == NOP else opcode | i)
            w(MEM + 4 * (base + 8), base + 8)
        for seed in seeds:
            for x in range(4):
                for y in range(4):
                    if x == y:
                        continue
                    w(CTRL, 0xf0)
                    w(IRQ, 255)
                    w(FORCE, seed)
                    w(CMD0 + 24 * x, 0)
                    w(CMD0 + 24 * y, 9)
                    w(CTRL, ((1 << x) | (1 << y)) * 257)
                    b.pause()
                    w(CTRL, 0)
                    both = (r(PC0 + 24 * y) << 16) | (r(PC0 + 24 * x) << 8)
                    record("%s-%d-%d%d" % (name, seed, x, y), both | (r(IRQ) & 255))


def host_races(b, record):
    # SM0 writes one flag every clock, so even an asynchronous host command
    # competes on a known edge. SM1 captures any one-cycle change in another flag.
    w, r = b.write, b.read
    fresh(b)
    w(EXEC0, 0)  # wrap from 0 to 0
    for name, register, write, wait in (
        ("w1c", IRQ, 0xc000, 0x2040), ("force", FORCE, 0xc040, 0x20c0),
    ):
        for i in range(8):
            code = (write | i, wait | i, 0xc000 | (i ^ 4), 3)
            for j, word in enumerate(code):
                w(MEM + j * 4, word)
            for trial in ("idle", "host", "race"):
                w(CTRL, 0x30)
                w(IRQ, 255)
                if register == IRQ:
                    w(FORCE, 1 << i)
                w(CMD0, 0)
                w(CMD1, 1)
                w(CTRL, 0x202 if trial == "host" else 0x303)
                b.pause()
                before = r(PC0 + 24)
                if trial != "idle":
                    w(register, 1 << i)
                b.pause()
                w(CTRL, 0)
                result = (before << 16) | (r(PC0 + 24) << 8) | (r(IRQ) & 255)
                record("%s-%d-%s" % (name, i, trial), result)


def side_delay(b, record):
    # SM1 wins a simultaneous SET. If SM0 retains any delay bits, its
    # later write instead leaves the output low. Keep side-set off pin 0.
    w, r = b.write, b.read
    fresh(b)
    for i, word in enumerate((NOP | 0x1f00, SET, 2, NOP, SET | 1, 5)):
        w(MEM + 4 * i, word)
    for optional in (0, 1):
        for width in range(8):
            w(CTRL, 0x30)
            w(EXEC0, DEFAULT | (optional << 30))
            w(PINS0, mapping(small=1, side=width) | (16 << 10))
            w(CMD0, 0)
            w(CMD1, 3)
            w(CTRL, 0x303)
            b.pause()
            w(CTRL, 0)
            pcs = (r(PC0 + 24) << 16) | (r(PC0) << 8)
            record("delay-%d-%d" % (optional, width), pcs | (r(OUT) & 1))


def probe(mem32, board, sleep_us):
    groups = (stopped, races, host_races, side_delay)
    run_groups(mem32, board, sleep_us, groups, "D3E", 18, 0xf0)


def emit():
    source = ["# Idle RP2040 only. Overwrites all four PIO0 machines and slots 0 through 17."]
    source += [f"{name} = {value}" for name, value in vars(P).items() if name.isupper()]
    functions = (mapping, fresh, pins, stopped, races, host_races, side_delay, run_groups, probe)
    source += [getsource(fn) for fn in functions]
    source += ['if __name__ == "__main__":', "    import machine, os, time",
               "    probe(machine.mem32, os.uname().machine, time.sleep_us)"]
    return "\n".join(source) + "\n"


def predictions(live=True):
    want = {}
    for n in range(64):
        mask = sum(1 << j for j in range(8) if (j - 6) % 32 < n)
        want[f"out-{n:02d}"] = mask * 257
    for n in range(8):
        clear = 256 - (1 << min(n, 5))
        optional = 256 - (1 << min(max(0, n - 1), 4))
        want[f"small-{n}"] = (clear << 16) | (clear << 8) | optional
    for i in range(32):
        bit = 1 << ((i & 4) | ((i + (i >> 4)) & 3))
        want[f"index-{i:02d}"] = ((255 - bit) << 8) | bit
    want["in-30-31"] = 0
    for gpio in (30, 31):
        for pol in (0, 1):
            want[f"gpio-{gpio}-{pol}"] = pol
    for i in range(1, 32):
        want[f"fifo-{i:02d}"] = 0x110000
    want["fifo-00"] = 0x101031
    if live:
        for group, start, end in (("set", 0, 255), ("clear", 255, 0), ("wait", 255, 0),
                                  ("tie", 0, 255), ("tie", 255, 255),
                                  ("consume", 0, 0), ("consume", 255, 255)):
            for x in range(4):
                for y in range(4):
                    if x != y:
                        want[f"{group}-{start}-{x}{y}"] = 0x110800 | end
        for kind in ("w1c", "force"):
            for i in range(8):
                waiting = 0x010100 | ((1 << i) if kind == "w1c" else 0)
                triggered = 0x010300 | (1 << (i ^ 4))
                want[f"{kind}-{i}-idle"] = waiting
                want[f"{kind}-{i}-host"] = triggered
                want[f"{kind}-{i}-race"] = waiting if kind == "w1c" else triggered
        for optional in range(2):
            for width in range(8):
                want[f"delay-{optional}-{width}"] = 0x050200 | int(width >= 5)
    return want


def emulator():
    def capture(bus):
        rows = []
        stopped(bus, lambda k, v: rows.append((k, v)))
        return rows
    return compare(run_stopped(capture), predictions(False))


def model():
    port = Model()
    port.sim.host.pio_compat(outputs=True, mov=True, ignore_delay=True, pad_inputs=True)
    return port


def test_emulator():
    delta = emulator()
    assert {name: got for name, (_, got) in delta.items()} == {
        **{f"out-{n:02d}": 0xc0c0 for n in range(27, 64)},
        "small-6": 0xc0c0e0, "small-7": 0x8080c0, "gpio-30-0": 1, "gpio-31-0": 1,
    }


def test_generated():
    from contextlib import redirect_stdout
    from io import StringIO
    import pytest
    from check_rehearsal import Memory

    class AllMachines(Memory):
        def __setitem__(self, address, value):
            assert 0x50200000 <= address <= 0x50200124 and 0 <= value <= 0xffffffff
            self.port.write(address - 0x50200000, value)

    ns = {"__name__": "board"}
    exec(emit(), ns)
    port = model()
    mem = AllMachines(port)
    del mem.values[0x502000fc], mem.values[0x50200114]
    capture = StringIO()
    with redirect_stdout(capture):
        ns["probe"](mem, "RP2040", mem.pause)
    assert port.read(CTRL) == port.read(FLEVEL) == port.read(IRQ) == pins(port) == 0
    text = capture.getvalue()
    assert check_log(text, predictions(), "D3E") == {}
    with pytest.raises(ValueError):
        check_log(text.replace("tie-255-03", "tie-255-30"), predictions(), "D3E")
    assert check_log(text.replace("tie-255-03 001108ff", "tie-255-03 00110800"),
                     predictions(), "D3E") == {"tie-255-03": (0x1108ff, 0x110800)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--emit", action="store_true")
    mode.add_argument("--model", action="store_true")
    mode.add_argument("--emulator", action="store_true")
    mode.add_argument("--read", type=Path)
    args = parser.parse_args()
    if args.emit:
        print(emit(), end="")
        raise SystemExit
    want = predictions(not args.emulator)
    if args.emulator:
        delta = emulator()
        print(f"{len(want)} stopped-machine observations on the unmodified emulator")
    elif args.read:
        delta = check_log(args.read.read_text(), want, "D3E")
        print(f"{len(want)} Pico observations")
    else:
        port = model()
        pairs = []
        for group in (stopped, races, host_races, side_delay):
            group(port, lambda k, v: pairs.append((k, v)))
        delta = compare(pairs, want)
        print(f"{len(want)} predictions, {port.sim.model.cycle} model clocks, no Pico")
    for key, (expected, got) in delta.items():
        print(f"{key:20s} predicted {expected:08x} observed {got:08x}")
    print(f"{len(delta)} differences")
    if not args.emulator and delta:
        raise SystemExit(1)
