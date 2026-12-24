# SPDX-License-Identifier: Apache-2.0
"""Generate a spare-Pico probe for side-set direction and branches into EXEC."""
import argparse
from inspect import getsource
from pathlib import Path

import on_pico as P
from on_pico import (
    CMD0, CMD1, CTRL, DEFAULT, DIR, EXEC0, EXEC1, FORCE, INLINE, IRQ, OPTIONAL,
    OUT, PC0, PINS1, PULL, PUSH, PUT, PUTDIR, RX1, SET, STICKY, TX0,
    fresh, mapping, pins, program, run_groups, shift,
)
from check_pico import Model, check_log, compare, run_stopped


def planes(b, record):
    w, r = b.write, b.read
    # Compare the two planes symmetrically. The first field is the
    # destination of the side-set. Optional 2-bit side-set occupies
    # bits 11:10 and its enable is bit 12. No pin mux is assigned.
    for name, use_dirs in (("dirs-", 1), ("levels-", 0)):
        fresh(b)
        same, other = (PUTDIR, PUT) if use_dirs else (PUT, PUTDIR)
        lower, opposite = (DIR, SET) if use_dirs else (SET, DIR)
        mode = DEFAULT | OPTIONAL | (use_dirs << 29) | INLINE | (2 << 19)
        w(PINS1, mapping(2, side=3))
        w(EXEC1, mode)
        w(CMD0, SET | 1)
        w(CMD0, DIR | 1)
        shift(b, 6, same | 4 | 0x1000)       # enabled OUT 2 side 0
        record(name + "priority", pins(b))
        w(EXEC1, mode | STICKY)
        shift(b, 6, other | 4 | 0x1c00)      # enabled OUT 2 side 3
        record(name + "split", pins(b))
        w(CMD0, lower | 1)
        w(CMD0, opposite | 1)
        record(name + "separate", pins(b))
        shift(b, 0, other | 4 | 0x1c00)      # disabled OUT side 3
        w(CMD0, opposite | 1)
        record(name + "transparent", pins(b))

        shift(b, 6, same | 4)                # now hold 2 on the same plane
        w(CMD0, lower | 1)
        record(name + "retained", pins(b))
        w(CMD1, 0xe03f)                     # SET X, 31
        shift(b, 1, 0x6024)                 # OUT X, 4 with enable bit clear
        w(CMD1, 0xa0c1)                     # MOV ISR, X
        w(CMD1, PUSH)
        w(CMD0, lower | 3)
        record(name + "nonpin", ((r(RX1) & 255) << 16) | pins(b))
        w(CMD1, 0x34c4)                     # WAIT 1 IRQ 4 side 1
        w(CMD0, lower | 3)
        b.pause()
        record(name + "blocked", (r(EXEC1) & 0x80000000) | pins(b))
        w(FORCE, 16)
        b.pause()
        record(name + "released", (r(EXEC1) & 0x80000000) | ((r(IRQ) & 255) << 16) | pins(b))
        shift(b, 1, same | 4 | 0x1000)      # disabled OUT side 0
        record(name + "suppressed", pins(b))
        w(CMD0, lower | 3)
        record(name + "lower", pins(b))


def branches(b, record):
    w, r = b.write, b.read

    def state():
        return ((r(EXEC0) & 0x80000000) | (r(PC0) << 24)
                | ((r(IRQ) & 255) << 16) | (r(OUT) & 255))

    for op, parent in (("mov", 0xa087), ("out", 0x60f0)):
        # Only successful commands are forced while the child is pending.
        # A stalling forced command would overwrite the shared latch.
        for kind, cmd in (("resume", None), ("taken", 3), ("untaken", 0x23),
                          ("samepc", 0xa0a1), ("restart", None)):
            tag = op + "-" + kind + "-"
            fresh(b)
            program(b, (parent, SET | 1, 2, SET | 2, 4))
            w(TX0, 0x20c4)                  # child WAIT 1 IRQ 4
            w(CMD0, PULL)
            w(CMD0, 0xe021)                 # X = 1, JMP !X will fall through
            w(CTRL, 0x101)
            b.pause()
            w(CTRL, 0)
            record(tag + "before", state())
            if kind == "restart":
                w(CTRL, 0x10)
            elif cmd is not None:
                w(CMD0, cmd)                # MOV PC, X writes PC back to 1
            w(CTRL, 0x101)
            b.pause()
            record(tag + "after", state())
            w(FORCE, 16)
            b.pause()
            record(tag + "finish", state())


def probe(mem32, board, sleep_us):
    run_groups(mem32, board, sleep_us, (planes, branches), "D3P", 5)


def emit():
    code = ["# Spare RP2040 only. Overwrites PIO0 SM0, SM1 and slots 0 through 4."]
    code += [f"{k} = {v}" for k, v in vars(P).items() if k.isupper()]
    code += [getsource(fn) for fn in (mapping, fresh, pins, shift, program, planes,
                                      branches, run_groups, probe)]
    code += ['if __name__ == "__main__":', "    import machine, os, time",
             "    probe(machine.mem32, os.uname().machine, time.sleep_us)"]
    return "\n".join(code) + "\n"


def predictions(direct=False):
    want = {}
    for name, a, b in (("dirs-", 8, 0), ("levels-", 0, 8)):
        def pair(side, other):
            return (side << a) | (other << b)

        want[name + "priority"] = pair(0, 1)
        want[name + "split"] = pair(3, 2)
        want[name + "separate"] = pair(1, 2)
        want[name + "transparent"] = pair(3, 1)
        want[name + "retained"] = pair(2, 1)
        want[name + "nonpin"] = (1 << 16) | pair(2, 1)
        want[name + "blocked"] = (1 << 31) | pair(1, 1)
        want[name + "released"] = pair(2, 1)
        want[name + "suppressed"] = pair(0, 1)
        want[name + "lower"] = pair(3, 1)

    for parent in ("mov", "out"):
        for kind in ("resume", "taken", "untaken", "samepc", "restart"):
            tag = f"{parent}-{kind}-"
            pending = kind == "resume" or (direct and kind == "untaken")
            parked = 0x04000002 if kind == "taken" else 0x02000001
            want[tag + "before"] = 0x01000000
            want[tag + "after"] = 0x01000000 if pending else parked
            want[tag + "finish"] = parked if pending else parked | 0x00100000
    return want


def emulator():
    def stopped(bus):
        rows = []
        bus.pause = lambda: None
        planes(bus, lambda k, v: rows.append((k, v)))
        return rows

    rows = run_stopped(stopped)
    return compare(rows, dict(list(predictions().items())[:20]))


def rehearsal(direct):
    from contextlib import redirect_stdout
    from io import StringIO
    from check_rehearsal import Memory

    port = Model(compatibility=not direct)
    if direct:
        port.sim.host.pio_compat(outputs=True, immediate=True)
    mem, output = Memory(port), StringIO()
    ns = {"__name__": "board"}
    exec(emit(), ns)
    with redirect_stdout(output):
        ns["probe"](mem, "RP2040", mem.pause)
    text = output.getvalue()
    assert check_log(text, predictions(direct), "D3P") == {}
    assert len(check_log(text, predictions(not direct), "D3P")) == 4
    assert port.read(CTRL) == port.read(P.OE) == port.read(IRQ) == port.read(P.FLEVEL) == 0


def test_next_clock():
    rehearsal(False)


def test_direct():
    import pytest
    from mimic import regs as R
    if not hasattr(R, "PIO_COMPAT_IMMEDIATE_LSB"):
        pytest.skip("direct issue needs bit 5")
    rehearsal(True)


def test_emulator():
    # Stopped emulator. The lower 3 remains visible during the forced WAIT.
    got = {"dirs-separate": 0x0101, "dirs-retained": 0x0101,
           "dirs-nonpin": 0x00010301, "dirs-blocked": 0x80000301,
           "dirs-released": 0x0301, "levels-separate": 0x0101,
           "levels-retained": 0x0101, "levels-nonpin": 0x00010103,
           "levels-blocked": 0x80000103, "levels-released": 0x0103}
    expected = predictions()
    assert emulator() == {k: (expected[k], value) for k, value in got.items()}


def test_assembly(tmp_path):
    import json
    import os
    import subprocess
    from mimic.asm import assemble

    code = """.pio_version rp2040
.program planes
.side_set 2 opt pindirs
out pindirs, 4 side 0
out pins, 4 side 3
out x, 4
wait 1 irq 4 side 1
.program branches
mov exec, osr
out exec, 16
set x, 1
jmp !x, 3
mov pc, x
"""
    source = tmp_path / "probe.pio"
    source.write_text(code)
    encoded = subprocess.check_output([os.environ["PIOASM"], "-o", "json", source])
    expected = {"planes": [0x7084, 0x7c04, 0x6024, 0x34c4],
                "branches": [0xa087, 0x60f0, 0xe021, 0x0023, 0xa0a1]}
    assert {p["name"]: [int(i["hex"], 16) for i in p["instructions"]]
            for p in json.loads(encoded)["programs"]} == expected
    assert {k: p.instructions for k, p in assemble(code).items()} == expected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--emit", action="store_true")
    mode.add_argument("--read", type=Path)
    mode.add_argument("--emulator", action="store_true")
    parser.add_argument("--immediate", action="store_true", help="predict direct issue for --read")
    args = parser.parse_args()
    if args.emit:
        print(emit(), end="")
        raise SystemExit
    if args.read:
        delta = check_log(args.read.read_text(), predictions(args.immediate), "D3P")
        print("50 Pico observations")
    else:
        delta = emulator()
        print("20 stopped emulator observations")
    for key, (want, got) in delta.items():
        print(f"{key:24s} predicted {want:08x} observed {got:08x}")
    print(f"{len(delta)} differences")
    if args.read and delta:
        raise SystemExit(1)
