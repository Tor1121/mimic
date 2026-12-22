"""Try to change the sample window over SPI while payload bits arrive."""
from mimic.sim import Sim
from test_ethernet_store_rx import RD

from lengths import Wire
from saved_switch import run_frames


def test_changes_during_the_payload():
    line = Wire(RD)
    line.mhz = 48
    sim = Sim(spi=True, pads=line.sample, mid=line.sample)
    busy = []

    def overlap(raw, reject):
        start = len(sim.out)
        ticks = line.send(raw)
        sim.run(480)
        # Ten microseconds after launch the preamble has ended. All four
        # SPI commands must finish before the shortest frame's last bit.
        assert line.event is not None
        before = len(sim.out)
        reject()
        after = len(sim.out)
        assert line.event is not None and 0 < after - before
        assert 480 == before-start and after-start < 2700
        sim.run(ticks-(after-start))
        busy.append((before-start, after-start))

    received = run_frames(sim.host, overlap, overlap=True)
    assert received == [(65, False), (65, True), (64, True)]
    assert len(busy) == 3 and len(set(busy)) == 1
