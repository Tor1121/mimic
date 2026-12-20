"""Wire measurements on the frozen chip, including setup and release."""
from pathlib import Path
import sys

import pytest

import test_i2c as bus
from mimic import regs as R
from mimic.asm import assemble
from mimic.drivers.i2c import I2C48
from mimic.drivers.wiegand import WiegandController, WiegandReader
from mimic.peers import I2CSlave
from util import Bench, EXAMPLES, pulses

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "verif"))
from pads.check import check
from pads.timing import NS, Wire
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
    def __init__(self, standard=False, clock=0, data=0, watchdog=None, spi=False):
        # Wire counts 25 ns samples in the old 40 MHz sweep. Reuse its
        # cancellation logic with integer sample counts at 48 MHz.
        self.clock, self.data = Wire(NS * clock), Wire(NS * data)
        self.slave = I2CSlave(bus.ADDR)
        self.scl, self.sda = [], []
        super().__init__(pads=self.pads, spi=spi)
        progs = assemble((EXAMPLES / "i2c_48.pio").read_text())
        self.master = I2C48(self.host, 0, progs, bus.SDA, standard_mode=standard, watchdog_log2=watchdog)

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


@pytest.mark.parametrize("stuck", [False, True])
def test_nack_and_watchdog_recovery(stuck):
    b = Controller(watchdog=9)
    b.slave.hold_scl = stuck
    assert b.master.write_blocking(bus.ADDR if stuck else 0x32, [1, 2]) == -1
    assert bool(b.bus.read(R.FDEBUG) & (1 << R.FDEBUG_WDT_LSB)) == stuck
    b.slave.hold_scl = False
    b.run(800)
    assert not b.master.check_error()
    assert b.master.write_blocking(bus.ADDR, [0x20, 0x55]) == 0
    assert b.slave.mem[0x20] == 0x55
    assert not any(o & e & 12 for o, e in zip(b.out, b.oe))


@pytest.mark.parametrize("pin", [-1, 7, 8])
def test_only_adjacent_releasable_pads(pin):
    b = Bench()
    start = len(b.out)
    with pytest.raises(ValueError, match="bidirectional"):
        I2C48(b.host, 0, {}, pin)
    with pytest.raises(ValueError, match="bidirectional"):
        WiegandReader(b.host, 0, None, pin, 1e6, open_drain=True)
    assert len(b.out) == start


@pytest.mark.parametrize("reg", [R.PAD_OUT_INV, R.PAD_OE_INV])
def test_reject_inverted_lines(reg):
    b = Bench()
    b.bus.write(reg, 1 << 3)
    with pytest.raises(ValueError, match="uninverted"):
        I2C48(b.host, 0, {}, 2)
    with pytest.raises(ValueError, match="uninverted"):
        WiegandReader(b.host, 0, None, 2, 1e6, open_drain=True)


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
    assert bus.decode_i2c(scl, sda) == [
        "S", (0xa0, True), (0x10, True), (0xde, True), (0xad, True), (0xbe, True), "P",
        "S", (0xa0, True), (0x11, True), "S", (0xa1, True), (0xad, True), (0xbe, False), "P",
        "S", (0xa1, True), (0, False), "P"]
    times = bus.bus_times(scl, sda, 1000 / 48)
    limits = bus.STANDARD_MODE if standard else FAST
    print(standard, delay, times)
    assert times.keys() == limits.keys()
    assert all(times[k] >= v for k, v in limits.items()), times
    period = 480 if standard else 120
    falls = [i for i in range(1, len(scl)) if scl[i - 1] and not scl[i]]
    spans = [y - x for x, y in zip(falls, falls[1:])]
    # 12 bytes including addresses, each with an ACK slot.
    assert min(spans) == period and spans.count(period) == 12 * 9
    # tVD;DAT and tVD;ACK include the first bit after each START and
    # any time spent rising. Measure all transitions during SCL low.
    valid = []
    for i in falls:
        end = scl.index(1, i)
        valid.extend(k - i for k in range(i, end) if sda[k] != sda[k - 1])
    print("latest data or ACK", max(valid))
    assert max(valid) * 1000 <= (3450 if standard else 900) * 48
    result = check(b.out, b.oe, (2, 3))
    assert not result.high and not result.together
    assert not b.oe[-1] & 12
    # The peer can answer in one clock. Check the controller's own
    # 300 ns hold separately on raw sink enables, before the pull-up.
    fall = None
    for i, oe in enumerate(b.oe[1:], 1):
        changed = oe ^ b.oe[i - 1]
        if changed & oe & 8:
            fall = i
        if changed & 4 and oe & 8:
            assert (i - fall) * 1000 >= 300 * 48


def test_controller_with_spi_host():
    # Register reads and writes now take hundreds of clocks. The bus
    # can pause between bytes but clocking within each byte stays exact.
    b = Controller(clock=15, data=15, spi=True)
    scl, sda = bus._three_transfers(b)
    times = bus.bus_times(scl, sda, 1000 / 48)
    assert all(times[k] >= v for k, v in FAST.items()), times
    falls = [i for i in range(1, len(scl)) if scl[i - 1] and not scl[i]]
    spans = [y - x for x, y in zip(falls, falls[1:])]
    assert min(spans) == 120 and spans.count(120) >= 12 * 8
    assert not any(o & e & 12 for o, e in zip(b.out, b.oe))


def test_maple_takeover(monkeypatch):
    # Same seed, store, machines, pins and independent reader as the survey.
    path = HELD / "runs2/maple_bus"
    monkeypatch.syspath_prepend(str(path))
    monkeypatch.setitem(sys.modules, "driver", load_test(path / "driver.py"))
    m = load_test(path / "test_maple_bus.py")
    rx = m.SOURCE[m.SOURCE.index(".program maple_rx"):]
    b = m.Bench(text=(EXAMPLES / "maple_tx.pio").read_text() + rx)
    sent = m.content(0)
    assert b.send(sent)
    assert m.own_read(b.wire()) == sent
    report = check(b.sim.out, b.sim.oe, (0, 1))
    assert not report.together
    assert not any(e & 3 for e in b.sim.oe[:267])
    assert b.sim.out[266] & 3 == 3 and b.sim.oe[267] & 3 == 3
    assert len(report.high) == 7020 and report.clocks == 9883
    # Only the latch while released should differ from the original.
    old = m.Bench()
    assert old.send(sent)
    assert check(old.sim.out, old.sim.oe, (0, 1)).together == {268: 3}
    assert b.sim.oe == old.sim.oe and b.wire() == old.wire()
    assert b.received() == sent
    assert not b.sim.oe[-1] & 3


def test_reader_releases_ones_and_idle():
    b = Bench(pads=lambda: (b.model.pads_out | ~b.model.pads_oe) & 3)
    p = assemble((EXAMPLES / "wiegand.pio").read_text())
    reader = WiegandReader(b.host, 0, p["wiegand_tx"], 0, 1e6, open_drain=True)
    door = WiegandController(b.host, 1, p["wiegand_rx"], 0, 1e6)
    cards = [(0x5a, 0x1234), (0xff, 0)]
    for facility, number in cards:
        reader.send_card(facility, number)
        mark = len(b.inp)
        b.run(28000)
        starts = [i for i in range(mark, len(b.inp)) if b.inp[i - 1] == 3 and b.inp[i] != 3]
        assert len(starts) == 26
        assert all(y - x == 1000 for x, y in zip(starts, starts[1:]))
    assert door.cards() == cards
    report = check(b.out, b.oe, (0, 1))
    assert not report.high and not report.together
    assert not b.oe[-1] & 3
    assert all((e & 3) != 3 for e in b.oe)
    # Sample the resolved input throughout. Sim.line mixes the new
    # enable with the previous input sample on the release clock.
    widths = pulses([v & 1 for v in b.inp], 0) + pulses([v >> 1 for v in b.inp], 0)
    assert widths == [50] * 52
