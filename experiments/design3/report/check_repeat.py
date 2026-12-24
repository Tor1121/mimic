"""Repeated polls on one armed chip. No host transactions between requests."""
import pytest

from mimic.sim import Sim
from bench import FAULTS, Probe, Traffic
from repeat import arm

FIRST = bytes.fromhex("7fc3ff018000a601")
SECOND = bytes.fromhex("de7362cb0019bb01")


def polls(requests, interval=4608):
    line = None

    def wire():
        return 8 if line is None else line.sample(sim.model.pads_oe, sim.model.pads_out)

    sim = Sim(pads=wire)
    arm(sim.host)
    sim.host.bus = service = Traffic(sim.host.bus)
    toggle = 0
    for report, fault in requests:
        pid = ("DATA0", "DATA1")[toggle]
        line = Probe(report, pid=pid, fault=fault, repeat=True)
        sim.run(interval)
        assert line.check(report if fault is None else None)
        if fault is None:
            toggle ^= 1
            assert line.ether_start > line.usb_end
        assert not sim.model.irq
        assert not sim.model.hold
        assert all(not f.rx and not f.tx for f in sim.model.fifo)
    assert service.reads == service.writes == 0


def test_repeat():
    polls([(FIRST, None), (SECOND, None), (bytes(8), None), (bytes([255] * 8), None)])


@pytest.mark.parametrize("fault", FAULTS)
def test_repeat_recovers(fault):
    polls([(SECOND, None), (FIRST, fault), (bytes(8), None), (FIRST, None)])
