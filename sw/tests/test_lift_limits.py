"""Wire measurements on the frozen chip, including setup and release."""
from pathlib import Path
import sys

import pytest

import test_i2c as bus
from mimic.asm import assemble
from mimic.drivers.wiegand import WiegandController, WiegandReader
from mimic.peers import I2CSlave
from util import Bench, EXAMPLES, official, pulses

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "verif"))
from pads.check import check
from pads.timing import Wire
from pads.cases import load_test, HELD

FAST = {
    "START held before the clock falls": 600,
    "clock high before a repeated START": 600,
    "clock high before a STOP": 600,
    "bus free between STOP and START": 1300,
    "clock low": 1300,
    "clock high": 600,
    "data set up before the clock rises": 100,
    "data held after the clock falls": 0,
}


class Controller(Bench):
    def __init__(self, standard=False, clock=0, data=0):
        # Wire counts 25 ns samples in the old 40 MHz sweep. Reuse its
        # cancellation logic with integer sample counts at 48 MHz.
        self.clock, self.data = Wire(25 * clock), Wire(25 * data)
        self.slave = I2CSlave(bus.ADDR)
        self.scl, self.sda = [], []
        super().__init__(pads=self.pads)
        self.master = bus.I2CMaster(self.host, 0, official("i2c/i2c.pio", "i2c"),
                                    official("i2c/i2c.pio", "set_scl_sda"), bus.SDA,
                                    clkdiv=15 if standard else 3.75, standard_mode=standard)

    def pads(self):
        sink = self.model.pads_oe & ~self.model.pads_out
        scl = self.clock.sample(sink & 8 or not self.slave.scl_out)
        sda = self.data.sample(sink & 4 or not self.slave.sda_out)
        self.slave.step(scl, sda)
        self.scl.append(scl)
        self.sda.append(sda)
        return scl << 3 | sda << 2


def test_released_from_reset():
    b = Controller()
    assert not any(e & 12 for e in b.oe)
    assert all(b.scl) and all(b.sda)


@pytest.mark.parametrize("standard", [False, True])
@pytest.mark.parametrize("delay", ["none", "both", "scl", "sda", "100ns"])
def test_controller_timing(standard, delay):
    # Round up the maximum release delay to a whole chip clock.
    n = 48 if standard else 15
    clock = {"both": n, "scl": n, "100ns": 5}.get(delay, 0)
    data = {"both": n, "sda": n, "100ns": 5}.get(delay, 0)
    b = Controller(standard, clock, data)
    scl, sda = bus._three_transfers(b)
    assert b.slave.mem[16:19] == [0xde, 0xad, 0xbe]
    times = bus.bus_times(scl, sda, 1000 / 48)
    limits = bus.STANDARD_MODE if standard else FAST
    print(standard, delay, times)
    assert times.keys() == limits.keys()
    assert all(times[k] >= v for k, v in limits.items()), times
    period = 480 if standard else 120
    falls = [i for i in range(1, len(scl)) if scl[i-1] and not scl[i]]
    spans = [y - x for x, y in zip(falls, falls[1:])]
    assert min(spans) == period and spans.count(period) >= 11 * 8
    result = check(b.out, b.oe, (2, 3))
    assert not result.high and not result.together


def test_maple_takeover(monkeypatch):
    # Same seed, store, machines, pins and independent reader as the survey.
    path = HELD / "runs2/maple_bus"
    monkeypatch.syspath_prepend(str(path))
    monkeypatch.setitem(sys.modules, "driver", load_test(path / "driver.py"))
    m = load_test(path / "test_maple_bus.py")
    b = m.Bench()
    sent = m.content(0)
    assert b.send(sent)
    assert m.own_read(b.wire()) == sent
    report = check(b.sim.out, b.sim.oe, (0, 1))
    assert not report.together
    assert len(report.high) == 7020 and report.clocks == 9883
    assert b.received() == sent
    assert not b.sim.oe[-1] & 3


def test_reader_releases_ones_and_idle():
    b = Bench(pads=lambda: (b.model.pads_out | ~b.model.pads_oe) & 3)
    p = assemble((EXAMPLES / "wiegand.pio").read_text())
    reader = WiegandReader(b.host, 0, p["wiegand_tx"], 0, 1e6)
    door = WiegandController(b.host, 1, p["wiegand_rx"], 0, 1e6)
    cards = [(0x5a, 0x1234), (0xff, 0)]
    for facility, number in cards:
        reader.send_card(facility, number)
        b.run(28000)
    assert door.cards() == cards
    report = check(b.out, b.oe, (0, 1))
    assert not report.high and not report.together
    assert not b.oe[-1] & 3
    assert all((e & 3) != 3 for e in b.oe)
    widths = pulses(b.line(0), 0) + pulses(b.line(1), 0)
    assert widths == [50] * 52
