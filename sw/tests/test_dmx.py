"""DMX512 transmitter: the program written in docs/tutorial.md."""
import random

from mimic.drivers.dmx import DmxTx
from mimic.peers import decode_dmx
from mimic.sim import Sim

from util import example, runs

PIN = 5


def test_frame_timing_and_contents():
    """With the FIFO kept fed, a slot is exactly 44 cycles: 250 kbit/s."""
    sim = Sim()
    sim.pads_in = 1 << PIN                        # the line is biased high when nothing drives it
    dmx = DmxTx(sim.host, 0, example("dmx_tx"), PIN, clk_hz=1e6)     # divider 1
    sim.run(50)
    assert set(sim.line(PIN)[-40:]) == {1}                           # idles high, no break yet
    rng = random.Random(1)
    a = [rng.randrange(256) for _ in range(24)]
    b = [0, 255, 0x55, 0xAA]
    dmx.send(a)
    dmx.send(b, start_code=0x17)
    sim.run(600)
    assert dmx.idle()
    wave = sim.line(PIN)
    assert decode_dmx(wave) == [[0] + a, [0x17] + b]
    lows = [n for v, n in runs(wave) if v == 0]
    assert lows[0] == 89                                             # break: at least 88 us
    start = wave.index(0)
    assert wave[start + 89:start + 89 + 12] == [1] * 12 and wave[start + 101] == 0    # mark: 12 us
    # start of slot 1 follows start of slot 0 by eleven bits
    first, second = start + 101, start + 101 + 44
    assert wave[second - 1] == 1 and wave[second] == 0 and wave[first] == 0


def test_full_frame():
    sim = Sim()
    sim.pads_in = 1 << PIN                        # the line is biased high when nothing drives it
    dmx = DmxTx(sim.host, 2, example("dmx_tx"), PIN, clk_hz=1e6)
    slots = [(7 * i + 3) & 0xFF for i in range(512)]
    dmx.send(slots)
    sim.run(600)
    assert decode_dmx(sim.line(PIN)) == [[0] + slots]


def test_over_spi_at_the_real_clock():
    """The same driver through the SPI port, 50 MHz clock, SPI at clk/8: the
    host is fast enough to keep 250 kbit/s fed, and a slow host only stretches
    the idle time between slots."""
    sim = Sim(spi=True)
    sim.pads_in = 1 << PIN
    dmx = DmxTx(sim.host, 0, example("dmx_tx"), PIN, clk_hz=50e6)
    slots = list(range(100, 130))
    dmx.send(slots)
    sim.run(4000)
    while not dmx.idle():
        sim.run(1000)
    sim.run(1000)                                 # the last stop bits
    wave = sim.line(PIN)[::50]                    # one sample per microsecond
    assert decode_dmx(wave) == [[0] + slots]
    dmx.send([1, 2, 3])
    sim.run(30000)                                # host goes quiet for 600 us mid-frame
    dmx.host.put(0, 4)
    sim.run(4000)
    assert decode_dmx(sim.line(PIN)[::50])[1] == [0, 1, 2, 3, 4]
