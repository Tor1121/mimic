# SPDX-License-Identifier: Apache-2.0
"""Probe TXSTALL on an empty nonblocking PULL, with positive and negative controls."""
import argparse
from inspect import getsource
from pathlib import Path

import on_pico as P
from on_pico import (
    CMD0, CTRL, EXEC0, FDEBUG, FLEVEL, PC0, PULL, PUSH, RIGHT, RX0, SHIFT0, TX0,
    fresh, mapping, program, run_groups,
)
from check_pico import Model, check_log, compare, run_stopped


def flags(b, report, stopped=False):
    w, r = b.write, b.read

    def start():
        fresh(b)
        # Complete one successful pull before each case. Also resets
        # persistent stall state in the stopped-machine emulator.
        w(TX0, 0x55)
        w(CMD0, PULL)
        w(CTRL, 0x10)
        w(CMD0, 0xe035)                    # SET X, 21
        w(CMD0, 0xe05b)                    # SET Y, 27
        w(FDEBUG, 0x01010101)

    def record(name, data=0):
        dbg = r(FDEBUG)
        value = r(EXEC0) & 0x80000000
        value |= (dbg & 0x01000000) | ((dbg & 1) << 16)
        report(name, value | ((r(FLEVEL) & 255) << 8) | (data & 255))

    def read_osr():
        w(CMD0, 0xa0c7)                   # MOV ISR, OSR
        w(CMD0, PUSH)
        return r(RX0)

    start()
    w(CMD0, PULL)                         # blocking PULL, no data
    record("blocked")
    w(FDEBUG, 1 << 24)
    b.pause()
    record("retry")
    w(TX0, 0x53)
    b.pause()
    record("filled", read_osr())
    w(FDEBUG, 1 << 24)
    record("clear")

    for name, cmd in (("mov", 0xa0e1), ("empty", 0x8080), ("ifempty", 0x80c0),
                      ("full", 0x80c0), ("available", 0x8080), ("threshold", 0x80c0),
                      ("auto", 0x8080), ("barrier", 0x8080)):
        start()
        if name in ("full", "barrier"):
            w(CMD0, 0xa0e2)               # MOV OSR, Y
        if name in ("auto", "barrier"):
            w(SHIFT0, RIGHT | (1 << 17))
        if name == "available":
            w(TX0, 0x53)
        if name == "threshold":
            w(SHIFT0, RIGHT | (8 << 25))
            w(TX0, 0x3210)
            w(CMD0, PULL)
            w(CMD0, 0x6068)               # OUT NULL, 8
        w(CMD0, cmd)
        w(SHIFT0, RIGHT)                  # no MOV OSR read during autopull
        record(name, read_osr())
        w(FDEBUG, 1 << 24)
        record(name + "-clear")

    start()
    for _ in range(4):
        w(CMD0, 0xa0c3)                   # MOV ISR, NULL
        w(CMD0, PUSH)
    w(CMD0, 0xa0c1)                       # MOV ISR, X
    w(CMD0, PUSH)                         # nonblocking, full RX FIFO
    record("dropped")
    r(RX0)
    w(CMD0, PUSH)                         # should push cleared ISR
    for _ in range(3):
        r(RX0)
    record("drained", r(RX0))
    w(FDEBUG, 1)
    record("rx-clear")
    if stopped:
        return

    start()
    program(b, (0xe035, 0x8080, 0xa0c7, PUSH, 4))
    w(CTRL, 0x101)
    b.pause()
    w(CTRL, 0)
    report("live-pc", r(PC0))
    record("live", r(RX0))
    w(FDEBUG, 1 << 24)
    record("live-clear")


def probe(mem32, board, sleep_us):
    run_groups(mem32, board, sleep_us, (flags,), "D3Q", 5)


def emit():
    lines = ["# Idle RP2040 only. Replaces PIO0 SM0, SM1 settings and slots 0 through 4."]
    lines += [f"{k} = {v}" for k, v in vars(P).items() if k.isupper()]
    lines += [getsource(fn) for fn in (mapping, fresh, program, flags, run_groups, probe)]
    lines += ['if __name__ == "__main__":', "    import machine, os, time",
              "    probe(machine.mem32, os.uname().machine, time.sleep_us)"]
    return "\n".join(lines) + "\n"


def predictions(noblock_flag=True):
    x = 21 | (int(noblock_flag) << 24)
    want = {"blocked": 0x81000000, "retry": 0x81000000, "filled": 0x01000053, "clear": 0}
    for name, value in (("mov", 21), ("empty", x), ("ifempty", x), ("full", 27),
                        ("available", 0x53), ("threshold", x), ("auto", x), ("barrier", 27)):
        want[name] = value
        want[name + "-clear"] = 0
    want.update({"dropped": 0x14000, "drained": 0x10000, "rx-clear": 0,
                 "live-pc": 4, "live": x, "live-clear": 0})
    return want


def emulator():
    def stopped(bus):
        rows = []
        bus.pause = lambda: None
        flags(bus, lambda k, v: rows.append((k, v)), True)
        return rows
    return compare(run_stopped(stopped), dict(list(predictions().items())[:23]))


def test_generated():
    from contextlib import redirect_stdout
    from io import StringIO
    from check_rehearsal import Memory

    ns, mem = {"__name__": "board"}, Memory(Model())
    exec(emit(), ns)
    capture = StringIO()
    with redirect_stdout(capture):
        ns["probe"](mem, "RP2040", mem.pause)
    assert check_log(capture.getvalue(), predictions(), "D3Q") == {}
    assert set(check_log(capture.getvalue(), predictions(False), "D3Q")) == {
        "empty", "ifempty", "threshold", "auto", "live"}


def test_emulator():
    delta = {key + "-clear": (0, 1 << 24)
             for key in ("empty", "ifempty", "full", "threshold", "auto", "barrier")}
    for key in ("full", "barrier"):
        delta[key] = (27, 0x01000015)
    assert emulator() == delta


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--emit", action="store_true")
    mode.add_argument("--read", type=Path)
    mode.add_argument("--emulator", action="store_true")
    args = parser.parse_args()
    if args.emit:
        print(emit(), end="")
        raise SystemExit
    if args.read:
        data = args.read.read_text()
        delta = check_log(data, predictions(), "D3Q")
        narrow = check_log(data, predictions(False), "D3Q")
        print(f"26 observations. Differences with nonblocking TXSTALL {len(delta)}, without {len(narrow)}")
    else:
        delta = emulator()
        print(f"23 stopped emulator observations, {len(delta)} differences")
    for key, (expected, value) in delta.items():
        print(f"{key:18s} design {expected:08x} observed {value:08x}")
    if args.read and delta and narrow:
        raise SystemExit(1)
