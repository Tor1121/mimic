"""IEEE 1149.1 TAP state diagram and serial register semantics."""
import random

import pytest

import sigrok
from mimic import regs as R
from mimic.asm import assemble
from mimic.drivers.jtag import JtagMaster
from mimic.drivers.jtag_target import JtagTarget
from util import Bench, EXAMPLES, example

TDI, TMS, TDO, TCK = 0, 1, 2, 3
ID = 0x4BA00477
PROGS = assemble((EXAMPLES / "jtag_target.pio").read_text())


def target(idcode=ID, initial=0):
    b = Bench()
    JtagTarget(b.host, PROGS, TDI, TMS, TDO, idcode, initial)
    return b


def loop():
    b = target()
    b.host.bus.write(R.SYSCFG, 1)       # internal loopback
    master = JtagMaster(b.host, 3, example("jtag"), TDI, TDO, TCK, clkdiv=24)
    master.reset()
    assert master.shift_dr(0, 32) == ID
    assert master.shift_ir(2, 2) == 1
    assert master.shift_dr(0x8000A5F1, 32) == 0
    assert master.shift_dr(0xF5, 32) == 0x8000A5F1
    assert master.shift_ir(3, 2) == 1
    assert master.shift_dr(0x59, 8) == 0xB2
    master.reset()
    assert master.shift_dr(0, 32) == ID
    return b


def test_loopback():
    loop()


class Controller:
    # IEEE 1149.1 TAP state diagram, indices are private to this model.
    # Each row lists destinations for TMS low and high respectively.
    (RESET, IDLE, SELECT_D, CAPTURE_D, SHIFT_D, EXIT1_D, PAUSE_D, EXIT2_D, UPDATE_D,
     SELECT_I, CAPTURE_I, SHIFT_I, EXIT1_I, PAUSE_I, EXIT2_I, UPDATE_I) = range(16)
    transitions = (
        (IDLE, RESET), (IDLE, SELECT_D), (CAPTURE_D, SELECT_I),
        (SHIFT_D, EXIT1_D), (SHIFT_D, EXIT1_D), (PAUSE_D, UPDATE_D),
        (PAUSE_D, EXIT2_D), (SHIFT_D, UPDATE_D), (IDLE, SELECT_D),
        (CAPTURE_I, RESET), (SHIFT_I, EXIT1_I), (SHIFT_I, EXIT1_I),
        (PAUSE_I, UPDATE_I), (PAUSE_I, EXIT2_I), (SHIFT_I, UPDATE_I), (IDLE, SELECT_D),
    )

    def __init__(self, idcode=ID, initial=0):
        self.b = target(idcode, initial)
        self.idcode = idcode
        self.state, self.instruction, self.user = self.RESET, 1, initial
        self.edges = set()

    def clock(self, tms, tdi=0, low=24, high=24):
        b, s = self.b, self.state
        self.edges.add((s, tms))
        start = len(b.out)
        b.pads_in = tdi << TDI | tms << TMS
        b.run(low)
        shifting = s in (self.SHIFT_I, self.SHIFT_D)
        # TDO has settled by the end of the low phase and remains
        # driven and stable through the entire high phase, even on exit.
        b.pads_in |= 1 << TCK
        b.run(high)
        assert all(bool(e & 1 << TDO) == shifting for e in b.oe[start + 20:]), s
        if shifting:
            assert all(v >> TDO & 1 == self.sr & 1 for v in b.out[start + 20:]), s
            self.sr = self.sr >> 1 | tdi << (self.width - 1)
        elif s == self.CAPTURE_I:
            self.sr, self.width = 1, 2
        elif s == self.CAPTURE_D:
            self.sr, self.width = {1: (self.idcode, 32), 2: (self.user, 32)}.get(self.instruction, (0, 1))
        self.state = self.transitions[s][tms]
        if self.state == self.RESET:
            self.instruction = 1
        elif self.state == self.UPDATE_I:
            self.instruction = self.sr
        elif self.state == self.UPDATE_D and self.instruction == 2:
            self.user = self.sr

    def reset(self):
        for v in (1, 1, 1, 1, 1, 0):
            self.clock(v)
        assert self.state == self.IDLE

    def scan(self, ir, data, length, pause=None):
        for v in ([1, 1, 0, 0] if ir else [1, 0, 0]):
            self.clock(v)
        for k in range(length):
            self.clock(int(k == length - 1 or k == pause), data >> k & 1)
            if k == pause:
                self.clock(0)
                self.clock(0, low=500, high=300)
                self.clock(1)
                self.clock(0)
        self.clock(1)
        self.clock(0)


def test_paused_scans_instruction_selection_and_user_retention():
    c = Controller()
    c.reset()
    c.scan(False, 0x12345678, 40, pause=15)
    c.scan(True, 2, 2, pause=0)
    c.scan(False, 0xC001DEAD, 32, pause=30)
    for bypass in (0, 3):
        c.scan(True, bypass, 2)
        c.scan(False, 0x4C, 8, pause=2)
    c.scan(True, 2, 2)
    assert c.user == 0xC001DEAD
    c.scan(False, 0x73, 32)
    c.reset()
    c.scan(False, 0, 32)
    c.scan(True, 2, 2)
    c.scan(False, 0, 32)


def test_all_transitions_and_reset_from_every_state():
    c = Controller()
    rng = random.Random(11491)
    for _ in range(1200):
        c.clock(rng.getrandbits(1), rng.getrandbits(1), rng.randrange(24, 55), rng.randrange(24, 43))
    assert len(c.edges) == 32
    for goal in range(16):
        while c.state != goal:
            c.clock(rng.getrandbits(1), rng.getrandbits(1))
        c.reset()
        c.scan(False, 0, 32)


@pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")
def test_sigrok_loopback():
    b = loop()
    wires = sigrok.pack(b.wave(TDI), b.wave(TMS), b.wave(TDO), b.wave(TCK))

    def scans(pin):
        out = sigrok.decode(wires, 24_000_000, "jtag:tdi=0:tms=1:tdo=2:tck=3",
                            "jtag=bitstring-" + pin, channels=4)
        return [(v[:2], int(v.split("(")[1].split(")")[0], 16), int(v.split(", ")[1].split()[0]))
                for v in out]

    assert scans("tdi") == [("DR", 0, 32), ("IR", 2, 2), ("DR", 0x8000A5F1, 32),
                            ("DR", 0xF5, 32), ("IR", 3, 2), ("DR", 0x59, 8), ("DR", 0, 32)]
    assert scans("tdo") == [("DR", ID, 32), ("IR", 1, 2), ("DR", 0, 32),
                            ("DR", 0x8000A5F1, 32), ("IR", 1, 2), ("DR", 0xB2, 8), ("DR", ID, 32)]


def test_configured_registers_and_update_without_shifting():
    c = Controller(0x10203041, 0xBAADF00D)
    c.reset()
    c.scan(False, 0xFFFFFFFF, 32)
    c.scan(True, 2, 2)
    # Select-DR, Capture-DR, Exit1-DR, Update-DR, Idle. No shift.
    for bit in (1, 0, 1, 1, 0):
        c.clock(bit)
    c.scan(False, 0x55, 32)
    # Capture-IR reads 01, so a direct update selects IDCODE.
    for bit in (1, 1, 0, 1, 1, 0):
        c.clock(bit)
    c.scan(False, 0, 32)


def test_reset_only_samples_tms_on_rising_edges():
    # Five ones reach Test-Logic-Reset. TMS can change during TCK low.
    # A sixth one at the rising edge must still leave IDCODE selected.
    c = Controller()
    for _ in range(5):
        c.clock(1)
    c.b.pads_in = 0
    c.b.run(30)
    c.clock(1)
    c.clock(0)
    c.scan(False, 0, 32)
