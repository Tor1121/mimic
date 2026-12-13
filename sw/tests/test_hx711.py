"""AVIA HX711 V2.0, pp. 3-5, table 3 and figure 2 (T1 through T4).
https://github.com/sparkfun/HX711-Load-Cell-Amplifier/blob/38228f8f6602e1349d7130c7a382a436ceaca26e/datasheets/hx711F_EN.pdf
"""
import pytest

from mimic.drivers.hx711 import Hx711
from mimic.sim import Sim
from util import example

DOUT, SCK = 6, 2


class Converter:
    """Drive DOUT from rising PD_SCK edges. The caller supplies each
    conversion and its ready time, omitting the analog settling interval.
    """
    def __init__(self, mhz, spi):
        self.mhz = mhz
        self.ready = None
        self.rise = self.fall = None
        self.sim = Sim(pads=self.pads, spi=spi)

    def conversion(self, value, wait_us, delay_ns):
        self.ready = len(self.sim.out) + wait_us * self.mhz
        self.delay = delay_ns * self.mhz // 1000
        self.bits = format(value & 0xFFFFFF, "024b")
        self.count = 0
        self.level = 0

    def pads(self):
        chip = self.sim.model
        assert not chip.pads_oe & (1 << DOUT)
        # Observe the last recorded clock. The returned input is sampled
        # one clock later, so allow the ADC's T2 delay up to that sample.
        t = len(self.sim.out) - 1
        high = bool(chip.pads_out & (1 << SCK))
        if self.ready is None or t + 1 < self.ready:
            assert not high
            return 1 << DOUT
        assert chip.pads_oe & (1 << SCK)
        if high and self.rise is None:
            assert (t - self.ready) * 10 >= self.mhz                # T1 >= 0.1 us
            if self.fall is not None:
                assert (t - self.fall) * 5 >= self.mhz             # T4 >= 0.2 us
            self.rise = t
            self.count += 1
            assert self.count <= 27
        if self.rise is not None:
            width = t - self.rise
            assert width <= 50 * self.mhz                          # T3 <= 50 us
            if width + 1 >= self.delay:
                self.level = int(self.bits[self.count - 1]) if self.count <= 24 else 1
            if not high:
                assert width * 5 >= self.mhz                       # T3 >= 0.2 us
                self.fall, self.rise = t, None
        return self.level << DOUT

    def selection(self):
        self.sim.run(10 * self.mhz)
        assert self.rise is None and self.level == 1
        assert self.count in (25, 26, 27)
        return {25: ("A", 128), 26: ("B", 32), 27: ("A", 64)}[self.count]


@pytest.mark.parametrize("mhz,spi", [(10, False), (40, True)])
def test_signed_samples_and_next_channel(mhz, spi):
    adc = Converter(mhz, spi)
    dev = Hx711(adc.sim.host, 3, example("hx711"), DOUT, SCK, mhz * 1e6)
    for sample, wait_us, delay_ns, channel, gain in [
        (-8388608, 100, 100, "B", 32),
        (8388607, 0, 0, "A", 64),
        (0, 37, 100, "A", 128),
        (-1, 2, 0, "B", 32),
        (0x55AA01, 64, 100, "A", 128),
        (-0x3210FE, 13, 100, "A", 64),
    ]:
        adc.conversion(sample, wait_us, delay_ns)
        assert dev.read(next_gain=gain) == sample
        assert adc.selection() == (channel, gain)


def test_no_clocks_if_not_ready_and_next_request_still_works():
    adc = Converter(10, False)
    dev = Hx711(adc.sim.host, 0, example("hx711"), DOUT, SCK, 10e6, watchdog_log2=10)
    with pytest.raises(TimeoutError, match="ready"):
        dev.read(next_gain=32)
    adc.conversion(-1234, 5, 100)
    assert dev.read() == -1234
    assert adc.selection() == ("A", 128)
