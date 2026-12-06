"""CAN on the line coder (stuffing on levels) and the CRC unit, against a bus
model written from the specification (mimic/peers_can.py).
EXPERIMENT: needs CODER_CTRL.LEVELS."""
import random

import pytest

from mimic import peers_can as can
from mimic.asm import assemble
from mimic.drivers.can import CanTx, setup_units
from mimic.sim import Sim

from util import EXAMPLES

TXD, RXD = 4, 5
BIT = 16                            # chip clocks a bit
PROGS = assemble((EXAMPLES / "can.pio").read_text())


class Bus:
    """The chip's TXD and RXD and one other node on a bus: the bus is
    dominant when either drives it so."""

    def __init__(self, node):
        self.node, self.level, self.seen = node, 1, []
        self.sim = Sim(pads=self.pads)
        setup_units(self.sim.host)

    def pads(self):
        m = self.sim.model if hasattr(self, "sim") else None
        ours = 1
        if m is not None and (m.pads_oe >> TXD) & 1:
            ours = (m.pads_out >> TXD) & 1
        theirs = self.node.clock(self.level)
        self.level = ours & theirs
        self.seen.append((ours, theirs))
        return self.level << RXD


def frames(seed, n):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        data = bytes(rng.choice([0, 255, rng.randrange(256)]) for _ in range(rng.randrange(9)))
        out.append((rng.choice([0, 0x7FF, rng.randrange(0x800)]), data))
    return out


@pytest.mark.parametrize("seed", range(4))
def test_frames_sent_are_heard_and_acknowledged(seed):
    """The host writes identifier and data; stuff bits and CRC are the
    chip's. Another node hears every frame, finds nothing wrong with it,
    and its acknowledgement is seen."""
    bus = Bus(can.Node(BIT))
    tx = CanTx(bus.sim.host, 0, PROGS["can_tx"], TXD, RXD, clk_hz=BIT * 1e6, bitrate=1e6)
    sent = [(0, b""), (0x7FF, bytes([0xFF] * 8)), (0x555, bytes(8)), (0x0F0, b"\x00\x00\x00\x1f")] + frames(seed, 6)
    acks = []
    for ident, data in sent:
        tx.send(ident, data)
        bus.sim.run(BIT * 150)
        acks += tx.acknowledged()
    assert bus.node.errors == []
    assert bus.node.heard == [(i, d, False) for i, d in sent]
    assert acks == [True] * len(sent)


def test_a_frame_nobody_acknowledges():
    bus = Bus(can.Node(BIT, ack=False))
    tx = CanTx(bus.sim.host, 0, PROGS["can_tx"], TXD, RXD, clk_hz=BIT * 1e6, bitrate=1e6)
    tx.send(0x123, b"\x01\x02")
    bus.sim.run(BIT * 150)
    assert bus.node.heard == [(0x123, b"\x01\x02", False)]
    assert tx.acknowledged() == [False]
