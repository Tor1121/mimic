# SPDX-License-Identifier: Apache-2.0
"""Play the original Pico probes on one selected chip. No board access.

Invoke as a pytest module with the chip's sw and verif/replay directories
on PYTHONPATH. NEW_TRACE must name a fresh directory per run.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import check_edges
import check_feedback
import check_force
import check_interactions
import check_pico
import check_status
import on_pico as P
import on_pico_latency as T
from mimic import model, regs as R

SOURCES = {
    "main": "e91b57b5f68f423d8289a4630add4b943f88046274424528a2343f4904ca73e4",
    "candidate-A": "354d2c72f65faf4608b56ead888be41638278d27133e947e60b8febad01a8c41",
    "C2": "3cddc28c425f1feee92a10e5724224c0d30dc0263531f422ed355b05c7ba30e2",
    "D2": "5b885dac6ca5f0bf787fc957085deb4cf83d456d40ff58488d49f7ebfd77f7c9",
    "E1": "ff3d29d412de780a0898643cc63d995f664af27ce078c5493353147652995d89",
}
VARIANT = os.environ["PICO_CHIP"]
OUTPUT = Path(os.environ["NEW_TRACE"])
assert sha256(Path(model.__file__).read_bytes()).hexdigest() == SOURCES[VARIANT]
OUTPUT.mkdir(exist_ok=True)


def port():
    bus = check_pico.Model(compatibility=False)
    if VARIANT not in ("main", "candidate-A"):
        # One fixed policy for every program in each profile.
        kw = {"immediate": True} if VARIANT == "D2" else {}
        if VARIANT == "E1":
            kw.update(measured=True, v0=True)
        bus.sim.host.pio_compat(outputs=True, mov=True, ignore_delay=True,
                                input_stage=True, pad_inputs=True, **kw)
        assert bus.sim.bus.read(R.PIO_COMPAT) == {"C2": 31, "D2": 63, "E1": 223}[VARIANT]
    return bus


def save(group, pairs):
    pairs = list(pairs)
    rows = dict(pairs)
    assert len(rows) == len(pairs) > 0
    with (OUTPUT / (group + ".json")).open("x") as f:
        json.dump([VARIANT, rows], f)


SUITES = {
    "D3": (P.stopped, P.running, P.corners),
    "D3E": (check_edges.stopped, check_edges.races, check_edges.host_races, check_edges.side_delay),
    "D3X": (check_force.cases,),
    "D3P": (check_interactions.planes, check_interactions.branches),
}


@pytest.mark.parametrize("tag", SUITES)
def test_programs(tag):
    bus, rows = port(), []
    for group in SUITES[tag]:
        group(bus, lambda label, value: rows.append((label, value)))
    save(tag, rows)


def test_status():
    save("D3S", check_status.capture(port()).items())


def test_feedback():
    bus, rows = port(), []
    bus.addr[0x38] = R.INPUT_SYNC_BYPASS
    bus.sim.bus.write(R.SYSCFG, 1 << R.SYSCFG_LOOPBACK_LSB)
    P.fresh(bus)
    check_feedback.samples(bus, lambda label, value: rows.append((label, value)), gpio=2)
    save("D3F2", rows)


def test_counter():
    bus, rows = port(), []

    def issue(reg, value, extra):
        bus.sim.bus.write(bus.addr[reg], value)
        # Original d92ecf66 rehearsal spacing. Compare the *relative* offset.
        bus.sim.run(8 + extra)
        bus.sim.bus.write(bus.addr[T.CTRL], 0)

    T.measure(bus, issue, lambda n, counts: rows.append((f"{n:02d}", counts)))
    save("D3T", rows)


def test_timing():
    # Same PC comparisons as the two MicroPython programs. Stopped reads only.
    b = port()
    w, r = b.write, b.read
    w(P.MEM, 0x8080)                 # PULL NOBLOCK twice
    w(P.MEM + 4, 0x8080)
    for clk in (P.CLK0, P.CLK1):
        w(clk, 1 << 16)
        w(clk + 4, 1 << 12)          # wrap 1 to 0

    def different():
        return int(r(P.PC0) != r(P.PC1))

    def trial(mask):
        w(P.CTRL, 0x30)
        w(P.CMD0, 0)
        w(P.CMD1, 0)
        assert not different()
        w(P.CTRL, 0x303)
        b.pause()
        w(P.CTRL, 3 | mask)
        b.pause()
        w(P.CTRL, 0)
        return different()

    zero = trial(0)
    w(P.CMD0, 1 - r(P.PC1))
    one = different()
    save("restart", zip(("same", "offset", "sm0", "sm1"),
                        (zero, one, trial(0x10), trial(0x20)), strict=True))
    w(P.MEM, 0xbf42)                 # NOP [31] then NOP
    w(P.MEM + 4, 0xa042)
    w(P.CLK0, 60000 << 16)

    def pulse():
        w(P.CTRL, 0x101)
        w(P.CTRL, 0)

    rows = []
    for action in ("none", "restart", "inject"):
        w(P.CTRL, 0x10)
        w(P.CMD0, 0)
        pulse()
        assert r(P.PC0) == 1
        if action == "restart":
            w(P.CTRL, 0x10)
        elif action == "inject":
            w(P.CMD0, 0xa042)
        assert r(P.PC0) == 1
        pulse()
        rows.append((action, int(r(P.PC0) == 0)))
    save("delay", rows)
