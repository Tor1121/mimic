# SPDX-License-Identifier: Apache-2.0
"""Digital controls only. No serial operations and no actual device readings."""
from contextlib import redirect_stdout
from io import StringIO

import pytest

import followup as F
from check_pico import Model, check_log
from check_rehearsal import Memory
import on_pico as P


def actual():
    ns = {"__name__": "board"}
    exec(F.emit(), ns)
    return ns["probe"]


@pytest.mark.parametrize("mode", ("C2", "E1", "E1-extension"))
def test_followup(mode):
    board = actual()
    port = Model(compatibility=False)
    kw = {} if mode == "C2" else dict(measured=True, v0=mode == "E1")
    port.sim.host.pio_compat(outputs=True, mov=True, ignore_delay=True, **kw)
    memory, output = Memory(port), StringIO()
    with redirect_stdout(output):
        board(memory, "RP2040", memory.pause)
    text = output.getvalue()
    expected = F.predicted(mode)
    assert len(expected) == 92
    assert check_log(text, expected, "D3Y") == {}
    assert port.read(P.CTRL) == port.read(P.FLEVEL) == port.read(P.IRQ) == 0
    assert port.read(P.OE) == port.read(P.OUT) == 0
    for rule in ("shift", "fill", "ones"):
        diff = check_log(text, F.predicted(mode, rule), "D3Y")
        assert diff and all(k.startswith(("side-6", "side-7")) for k in diff)
    with pytest.raises(ValueError):
        check_log(text.replace("dirs-irqwait-auto", "dirs-irqwait-both"), expected, "D3Y")
    with pytest.raises(ValueError):
        check_log(text[:-4], expected, "D3Y")


def test_preflight():
    board = actual()
    with pytest.raises(RuntimeError, match="RP2040 only"):
        board(Memory(), "RP2350", None)
    for addr, val in ((0x50200044, 0), (0x50200000, 1), (0x50200040, 1),
                      (0x50200030, 1), (0x5020000c, 1), (0x502000cc, 1 << 31),
                      (0x502000e4, 1 << 17), (0x40014004, 6), (0x400140ec, 6)):
        mem = Memory()
        mem.values[addr] = val
        with pytest.raises(RuntimeError):
            board(mem, "RP2040", None)


def test_interrupted():
    port = Model()
    mem = Memory(port)

    def stop(us):
        raise KeyboardInterrupt()

    with redirect_stdout(StringIO()), pytest.raises(KeyboardInterrupt):
        actual()(mem, "RP2040", stop)
    assert port.read(P.CTRL) == port.read(P.FLEVEL) == port.read(P.IRQ) == 0
    assert port.read(P.OE) == port.read(P.OUT) == 0


def test_independent_cases():
    e1, old, ext = F.predicted(), F.predicted("C2"), F.predicted("E1-extension")
    assert set(e1) == set(old) == set(ext)
    assert {k for k in e1 if e1[k] != ext[k]} == {
        "pindirs-write", "pindirs-lower", "pindirs-low-write", "pindirs-low-lower",
    }
    assert e1["invert-write"] == e1["reverse-write"] == e1["rev31-write"] == 2
    assert e1["invert-low-lower"] == e1["reverse-low-lower"] == e1["rev31-low-lower"] == 1
    assert old["levels-irqwait-both"] == 0x01100001 and e1["levels-irqwait-both"] == 0x02100000
    assert old["dirs-irqwait-auto"] == 0x35000100 and e1["dirs-irqwait-auto"] == 0x35000000
    assert F.predicted(width="shift")["side-7-0-ff-00"] == 0x83
    assert F.predicted(width="shift")["side-6-1-ff-10"] == 0xe1
    assert F.predicted(width="ones")["side-7-0-ff-00"] == 0x83
    assert F.predicted(width="ones")["side-7-0-00-00"] == 3
