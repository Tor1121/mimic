"""Closed-loop threshold-delay experiment with the repository I2C test peer."""
import test_i2c as bus

NS = 25
LIMITS = {"standard": (4700, 4000, 250), "fast": (1300, 600, 100)}
DELAYS = (0, 100, 300, 1000)


class Wire:
    """Already pulled up at reset. Any sink cancels a pending rise."""
    def __init__(self, ns):
        assert ns >= 0 and ns % NS == 0
        self.delay = ns // NS
        self.remaining = 0

    def sample(self, low):
        if low:
            self.remaining = self.delay
            return 0
        if self.remaining:
            self.remaining -= 1
            return 0
        return 1


class DelayedBus(bus.I2CBench):
    def __init__(self, mode, ns):
        self.clock, self.data = Wire(ns), Wire(ns)
        standard = mode == "standard"
        div = bus.I2CMaster.standard_clkdiv(40_000_000) if standard else 100 / 32
        super().__init__(standard_mode=standard, clkdiv=div)

    def _pads(self):
        sinks = self.model.pads_oe & ~self.model.pads_out
        scl = self.clock.sample(sinks & (1 << bus.SCL) or not self.slave.scl_out)
        sda = self.data.sample(sinks & (1 << bus.SDA) or not self.slave.sda_out)
        self.slave.step(scl, sda)
        self.scl.append(scl)
        self.sda.append(sda)
        return (scl << bus.SCL) | (sda << bus.SDA)


def measure(mode, ns):
    bench = DelayedBus(mode, ns)
    # Same sequence as test_i2c._three_transfers. Keep measuring after
    # a failed repeated START, so a partial capture cannot look like a pass.
    bench.scl, bench.sda = [], []
    master = bench.master
    write = master.write_blocking(bus.ADDR, [0x10, 0xde, 0xad, 0xbe])
    pair = master.write_read_blocking(bus.ADDR, [0x11], 2)
    last = master.read_blocking(bus.ADDR, 1)
    bench.run(600)
    times = bus.bus_times(bench.scl, bench.sda, NS)
    minima = (times["clock low"], times["clock high"],
              times["data set up before the clock rises"])
    return bench, minima, (write, pair, last)
