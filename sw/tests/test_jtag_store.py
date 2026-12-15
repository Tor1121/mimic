"""Test the target with another chip as controller and independent TAP walks."""
import random

import pytest

import sigrok
from mimic import regs as R
from mimic.drivers.jtag import JtagMaster
from mimic.drivers.jtag_store import JtagStoreTarget
from mimic.peers import Tap
from mimic.sim import Sim
from util import example

CODE = 0x9041BA27


@pytest.mark.parametrize("divider", [16, 20, 25])
def test_chain_through_two_chips(divider):
    target = Sim()
    tap = JtagStoreTarget(target.host, 1, 0, 2, 3, CODE)

    def wires():
        target.pads_in = controller.model.pads_out & 11
        target.run(1)
        return target.model.pads_out & target.model.pads_oe

    controller = Sim(pads=wires)
    ctl = JtagMaster(controller.host, 0, example("jtag"), 0, 2, 3, clkdiv=divider)
    ctl.reset()
    assert ctl.shift_dr(0, 32) == CODE
    for ir in (3, 0, 2):
        assert ctl.shift_ir(ir, 2) == 1
        assert ctl.shift_dr(0x35, 8) == 0x6A
    assert ctl.shift_ir(1, 2) == 1
    assert ctl.shift_dr(0x76543210, 64) == (0x76543210 << 32) | CODE
    ctl.shift_ir(3, 2)
    ctl.reset()
    assert ctl.shift_dr(0, 32) == CODE
    tap.stop()
    assert not target.model.sm_enable and target.bus.read(R.STREAM_RX) == 0
    if sigrok.HAVE:
        wave = [pins | (out & oe) for pins, out, oe in zip(target.inp, target.out, target.oe)]
        bits = sigrok.decode(wave, 40_000_000, "jtag:tdi=0:tms=1:tdo=2:tck=3",
                             "jtag=bitstring-tdo", channels=4)
        assert sum(hex(CODE) in line.lower() for line in bits) == 2, bits
        assert sum("0x6a" in line.lower() for line in bits) == 3, bits


class TwoBitTap(Tap):
    USER = -1                         # all non-IDCODE instructions bypass

    def _rise(self, tms, tdi):
        capture = self.state == "CapIR"
        super()._rise(tms, tdi)
        if capture:
            self.sr, self.len = 1, 2


def test_every_tap_transition_including_pause_and_resume():
    rng = random.Random(8)
    sim = Sim()
    tap = JtagStoreTarget(sim.host, 3, tdi=5, tdo=7, tck=0, idcode=CODE)
    ref = TwoBitTap(CODE)
    ref.state, ref.ir = "TLR", 1
    seen = set()
    for _ in range(1400):
        tms, tdi = rng.getrandbits(1), rng.getrandbits(1)
        seen.add((ref.state, tms))
        ref.step(0, tms, tdi)
        pads = (tms << 6) | (tdi << 5)
        sim.pads_in = pads
        sim.run(20 + rng.randrange(9))
        # The bit and its enable are stable into the rising edge and
        # for the entire high phase. Release throughout pauses and exits.
        start = len(sim.out) - 10
        sim.pads_in = pads | 1
        sim.run(20 + rng.randrange(9))
        driven = ref.state in ("ShDR", "ShIR")
        assert set(sim.oe[start:]) == {0x80 if driven else 0}
        if driven:
            assert {v >> 7 & 1 for v in sim.out[start:]} == {ref.tdo}
        ref.step(1, tms, tdi)
    assert len(seen) == 32
    tap.stop()
    assert not sim.model.pads_oe


def test_invalid_wiring_and_codes():
    sim = Sim()
    for args in [(0, 8, 3, CODE), (3, 4, 5, CODE), (15, 0, 1, CODE),
                 (0, 2, 3, 2), (0, 2, 3, 0x100000001)]:
        with pytest.raises(ValueError):
            JtagStoreTarget(sim.host, 0, *args)
    assert not sim.model.sm_enable
