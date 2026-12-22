# SPDX-License-Identifier: Apache-2.0
"""Exercise the board script and reject incomplete or altered captures."""
from contextlib import redirect_stdout
from io import StringIO

import pytest

import on_pico as P
from check_pico import Model, check_log, emulator, rehearse


class Memory:
    """Test the board entry point. Only the live PIO addresses go to the model."""
    def __init__(self, port=None):
        self.port = port
        self.values = {0x50200044: 0x200404, **{0x40014004 + gpio * 8: 31 for gpio in range(30)}}
        for offset in (0x12c, 0x130, 0x138, 0x13c, 0xfc, 0x114):
            self.values[0x50200000 + offset] = 0

    def __getitem__(self, address):
        if address in self.values or self.port is None:
            return self.values.get(address, 0)
        value = self.port.read(address - 0x50200000)
        # MicroPython's mem32 can return a signed word.
        return value if value < (1 << 31) else value - (1 << 32)

    def __setitem__(self, address, data):
        assert self.port is not None and 0x50200000 <= address <= 0x502000f4
        assert 0 <= data <= 0xffffffff
        self.port.write(address - 0x50200000, data)

    def pause(self, us):
        assert us == 20
        self.port.pause()


def test_board():
    port = Model()
    mem = Memory(port)
    capture = StringIO()
    with redirect_stdout(capture):
        P.probe(mem, "Pico with RP2040", mem.pause)
    assert port.read(P.CTRL) == port.read(P.FLEVEL) == port.read(P.IRQ) == 0
    assert port.read(P.OE) == port.read(P.OUT) == 0
    data = capture.getvalue()
    assert check_log(data.replace("\n", "\r\n")) == {}
    assert check_log(data.replace("57ffffff", "00000015")) == {"op3": (0x57ffffff, 21)}
    rows = data.splitlines()
    for bad in (rows[:-1], rows[1:], rows + rows[-1:], rows[:2] + rows[3:],
                [rows[0], rows[2], rows[1], *rows[3:]]):
        with pytest.raises(ValueError):
            check_log("\n".join(bad))
    for old, new in (("readback", "plain"), ("RP2040", "RP2350"), ("001", "002"),
                     ("57ffffff", "57fffffg"), ("57ffffff", "57fffffff")):
        with pytest.raises(ValueError):
            check_log(data.replace(old, new))


def test_preflight():
    mem = Memory()
    with pytest.raises(RuntimeError, match="RP2040 only"):
        P.probe(mem, "RP2350", mem.pause)
    for address, value in (
        (0x50200044, 0), (0x50200000, 8), (0x5020000c, 1),
        (0x50200030, 1), (0x5020012c, 1), (0x50200138, 1),
        (0x50200130, 1), (0x5020013c, 1), (0x50200040, 1),
        (0x502000cc, 1 << 31), (0x50200114, 1 << 17), (0x400140ec, 6),
    ):
        mem = Memory()
        mem.values[address] = value
        with pytest.raises(RuntimeError):
            P.probe(mem, "RP2040", mem.pause)


def test_cleanup_on_interrupt():
    port = Model()

    def interrupt(us):
        raise KeyboardInterrupt()

    with redirect_stdout(StringIO()), pytest.raises(KeyboardInterrupt):
        P.probe(Memory(port), "RP2040", interrupt)
    assert port.read(P.CTRL) == port.read(P.FLEVEL) == port.read(P.IRQ) == 0
    assert port.read(P.OE) == port.read(P.OUT) == 0


# The old chip and the emulator both ignore the data path settings and
# leave MOV operation 3 unchanged. List every expected disagreement.
IGNORED = {
    "suppress": 0x60a, "above-shift": 0x60a, "stopped": 1, "idle-latch": 1,
    "hold-set": 2, "hold-mov": 1, "hold-dirs": 0x301, "hold-setdirs": 0x101,
    "switch-plane": 0x101, "replace-mask": 3, "remap": 0, "set-remap": 0,
    "reselect": 3, "zero-width": 3, "left-suppressed": 3, "side-suppressed": 1,
    "op3": 21,
}


def test_control():
    delta, _ = rehearse(compatibility=False)
    assert {k: got for k, (_, got) in delta.items()} == {
        **IGNORED, "readback": 0x1f000, "disabled": 0x30, "reenabled": 0x30,
        "live-set": 0x30003, "live-mov": 0x30003, "live-setdirs": 0x30300,
        "live-outdirs": 0x30300, "out-stall": 0x10003, "stall-side": 1,
        "after-side": 0, "forced31": 2, **{f"sel{n:02d}": 0x300030 for n in range(32)},
    }


def test_keep_delay():
    assert rehearse(ignore_delay=False)[0] == {"forced31": (1, 2)}


def test_emulator():
    delta, n = emulator()
    assert n == 41
    assert {k: got for k, (_, got) in delta.items()} == {
        **IGNORED, "double-join": 0x01000100, "out33": 0xfc, "set7": 0x80,
        "side7": 0x80, "movdirs": 0, "wait-jmp1": 0,
    }
