"""DMX512: the transmitter written in docs/tutorial.md, a receiver, and the
two-machine bridge from a lighting desk to an LED strip."""
import random

import pytest

from mimic import regs as R
from mimic.asm import assemble
from mimic.drivers.dmx import DmxRx, DmxToLeds, DmxTx
from mimic.peers import decode_dmx, decode_leds, dmx_line
from mimic.sim import Sim

from util import EXAMPLES, example, official, runs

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


def test_what_a_slot_costs_the_host_over_spi():
    """The tutorial's figure: a look at the FIFO status and one byte into the
    FIFO are 480 clocks at SPI's ordinary speed (a read of five bytes and a
    write of two, 64 clocks a byte, and the pauses between), 12 us at 40 MHz,
    against the 44 us of a slot."""
    sim = Sim(spi=True)
    sim.pads_in = 1 << PIN
    DmxTx(sim.host, 0, example("dmx_tx"), PIN, clk_hz=40e6)
    before = len(sim.out)
    sim.host.put_blocking(0, 1)
    assert len(sim.out) - before == 480


def test_over_spi_at_the_real_clock():
    """The same driver through the SPI port, 40 MHz clock, SPI at clk/8: the
    host is fast enough to keep 250 kbit/s fed, and a slow host only stretches
    the idle time between slots."""
    sim = Sim(spi=True)
    sim.pads_in = 1 << PIN
    dmx = DmxTx(sim.host, 0, example("dmx_tx"), PIN, clk_hz=40e6)
    slots = list(range(100, 130))
    dmx.send(slots)
    sim.run(4000)
    while not dmx.idle():
        sim.run(1000)
    sim.run(1000)                                 # the last stop bits
    wave = sim.line(PIN)[::40]                    # one sample per microsecond
    assert decode_dmx(wave) == [[0] + slots]
    dmx.send([1, 2, 3])
    sim.run(24000)                                # host goes quiet for 600 us mid-frame
    dmx.host.put(0, 4)
    sim.run(4000)
    assert decode_dmx(sim.line(PIN)[::40])[1] == [0, 1, 2, 3, 4]


# --- receiving, and the bridge to an LED strip -------------------------------
# The model's clock is 8 MHz here: 32 clocks to a DMX bit, 10 to an LED bit.

CLK, DMX_BIT, LED_BIT, LED_RESET = 8e6, 32, 10, 400         # 400 clocks: 50 us, the shortest reset of any strip
DMX_IN, LED = 2, 9
RX = assemble((EXAMPLES / "dmx_rx.pio").read_text())


def play(wave, pin):
    """A Sim whose pad `pin` follows `wave`, a sample a clock, then stays high."""
    state = {"i": -1, "go": False}

    def pads():
        if state["go"]:
            state["i"] += 1
        i = state["i"]
        return (wave[i] if 0 <= i < len(wave) else 1) << pin
    sim = Sim(pads=pads)
    sim.play = lambda: state.update(go=True)
    return sim


def test_the_receiver_takes_the_levels_of_frames_with_start_code_0():
    a, c = [1, 2, 3, 0, 255, 0x55, 0xAA], [200, 100]
    wave = dmx_line([[0] + a, [0x17, 9, 9, 9], [0] + c, [0]], DMX_BIT)       # the second frame is not levels; the last is empty
    sim = play([1] * 40 + [0] * (5 * DMX_BIT) + [1] * 400 + wave, DMX_IN)     # and before the first break: a slot that belongs to nothing
    rx = DmxRx(sim.host, 0, RX["dmx_rx"], DMX_IN, CLK)
    sim.play()
    got, flags = [], 0
    for _ in range(len(wave) // 200 + 8):
        sim.run(200)
        got += rx.levels()                              # read often: the FIFO holds four
        if sim.host.bus.read(R.IRQ) & 0x10:             # the flag at each break
            flags += 1
            sim.host.bus.write(R.IRQ, 0x10)
    assert got == a + c
    assert flags == 4


# The three tests that follow were written after faults planted in the
# receiver and in `leds` (verif/mutation/programs.py) had passed every test
# above: 31 of 94.

def received(sim, wave):
    rx = DmxRx(sim.host, 0, RX["dmx_rx"], DMX_IN, CLK)
    sim.play()
    got = []
    for _ in range(len(wave) // 200 + 6):
        sim.run(200)
        got += rx.levels()
    return got


def test_a_frame_with_another_start_code_is_skipped_whatever_its_slots_hold():
    """Zeros among the slots of a frame that is not levels: a receiver that
    took one of them for a start code would hand the slots after it to the
    strip as levels."""
    wave = dmx_line([[0x17, 0, 0, 5, 0, 7], [0x55, 0, 1, 2], [0, 9, 8], [0xCC, 0, 0, 0, 1], [0, 0, 3]], DMX_BIT)
    assert received(play(wave, DMX_IN), wave) == [9, 8, 0, 3]


def test_nothing_is_taken_before_the_first_break():
    """Switched on in the middle of a frame: slots, and the first of them a
    zero, as a start code would be. None of it is levels until a break has
    been seen."""
    slots = dmx_line([[0, 5, 6, 0, 7]], DMX_BIT, brk=0, mark=0, idle=10)       # no break in front of them
    frame = dmx_line([[0, 1, 2]], DMX_BIT)
    wave = slots + frame
    assert received(play(wave, DMX_IN), wave) == [1, 2]


@pytest.mark.parametrize("percent", [-4, -2, 0, 2, 4])
def test_the_receiver_with_a_desk_whose_clock_is_off(percent):
    levels = [0, 255, 1, 128, 0x7F, 0xFE]
    wave = dmx_line([[0] + levels], DMX_BIT)
    step = 1 + percent / 100
    wave = [wave[int(i * step)] for i in range(int(len(wave) / step))]
    sim = play(wave, DMX_IN)
    rx = DmxRx(sim.host, 0, RX["dmx_rx"], DMX_IN, CLK)
    sim.play()
    got = []
    for _ in range(len(wave) // 200 + 4):
        sim.run(200)
        got += rx.levels()
    assert got == levels


def led_programs():
    yield "ours", RX
    yield "the official ws2812.pio", {"dmx_rx": RX["dmx_rx"], "leds": official("ws2812/ws2812.pio", "ws2812")}


@pytest.mark.parametrize("which", ["ours", "the official ws2812.pio"])
@pytest.mark.usefixtures("pico_timing")
def test_a_lighting_desk_drives_an_led_strip_with_no_host(which):
    """dmx_rx on machine 0, an LED strip program on machine 1, a FIFO link
    between them. Three frames from a desk: each comes out as one run of
    bytes on the strip's line, the same bytes, and the pauses between two
    bytes of a frame are shorter than any strip's reset time while the pause
    between two frames is longer. The host does nothing after set-up."""
    frames = [[0, 255, 0, 0, 0, 255, 0, 0, 0, 255], [0x17, 1, 2, 3], [0] + list(range(100, 130)), [0, 7]]
    wave = dmx_line(frames, DMX_BIT)
    sim = play(wave, DMX_IN)
    DmxToLeds(sim.host, 0, dict(led_programs())[which], DMX_IN, LED, CLK)
    sim.play()
    sim.run(len(wave) + 2000)
    line = sim.line(LED)
    assert decode_leds(line, LED_BIT, LED_RESET) == [f[1:] for f in frames if f[0] == 0]
    lows = [n for v, n in runs(line) if v == 0]
    assert max(n for n in lows if n < LED_RESET) <= 11 * DMX_BIT - 7 * LED_BIT          # 35 us between two bytes at most
    assert min(n for n in lows if n > LED_RESET) >= (23 + 3 + 11) * DMX_BIT              # a break, a mark and a start code: 148 us


def test_the_strip_s_bits_are_the_lengths_the_program_says():
    """`leds`: a bit is ten ticks, high for three (a 0) or six (a 1). The
    decoder of the test above takes anything near that, as a strip does,
    and so let a tick more or less pass. Here every pulse is measured."""
    frames = [[0, 0x00, 0xFF, 0xA5, 0x5A, 0x01, 0x80]]
    wave = dmx_line(frames, DMX_BIT)
    sim = play(wave, DMX_IN)
    DmxToLeds(sim.host, 0, RX, DMX_IN, LED, CLK)
    sim.play()
    sim.run(len(wave) + 2000)
    line = sim.line(LED)
    assert decode_leds(line, LED_BIT, LED_RESET) == [frames[0][1:]]
    pulses = runs(line)
    first = next(i for i, (v, n) in enumerate(pulses) if v == 1)
    highs = [n for v, n in pulses[first:] if v == 1]
    assert len(highs) == 48 and set(highs) == {3, 6}
    bits = [b for byte in frames[0][1:] for b in [(byte >> k) & 1 for k in range(7, -1, -1)]]
    assert [n == 6 for n in highs] == [bool(b) for b in bits]
    lows = [n for v, n in pulses[first:] if v == 0]
    inside = [(lows[i], bits[i]) for i in range(48) if i % 8 != 7]        # the low after a bit, not counting the wait for the next byte
    assert all(low == (4 if bit else 7) for low, bit in inside), inside


def test_a_desk_that_pauses_between_slots_makes_the_strip_latch_early():
    """The limit of forwarding byte by byte, as the driver's notes say: DMX512
    allows a pause between slots, a strip takes a pause for the end."""
    wave = dmx_line([[0, 1, 2, 3]], DMX_BIT, between=8)             # 32 us more between slots
    sim = play(wave, DMX_IN)
    DmxToLeds(sim.host, 0, RX, DMX_IN, LED, CLK)
    sim.play()
    sim.run(len(wave) + 2000)
    assert decode_leds(sim.line(LED), LED_BIT, LED_RESET) == [[1], [2], [3]]


def test_a_desk_and_a_strip_on_one_chip():
    """Machine 3 is the desk (dmx_tx, fed by the host), its pin read back
    inside the chip (SYSCFG.LOOPBACK); machines 0 and 1 are the bridge. What
    the host writes as DMX512 levels comes out as LED bytes."""
    PIN = 5
    sim = Sim()
    sim.host.bus.write(R.SYSCFG, sim.host.bus.read(R.SYSCFG) | (1 << R.SYSCFG_LOOPBACK_LSB))
    desk = DmxTx(sim.host, 3, example("dmx_tx"), PIN, clk_hz=CLK)
    DmxToLeds(sim.host, 0, RX, PIN, LED, CLK)
    sim.run(200)
    first, second = [10, 20, 30, 40, 50, 60], [255, 254, 253]
    desk.send(first)
    sim.run(6000)
    desk.send(second)
    sim.run(6000)
    assert decode_dmx(sim.line(PIN)[::8]) == [[0] + first, [0] + second]
    assert decode_leds(sim.line(LED), LED_BIT, LED_RESET) == [first, second]


def test_the_demo_script_runs(tmp_path):
    import subprocess
    import sys
    r = subprocess.run([sys.executable, str(EXAMPLES / "dmx_leds_demo.py"), str(tmp_path / "out.vcd")],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert "the strip was sent:               [[0, 255, 0, 255, 0, 0, 0, 0, 255], [0, 32, 0, 32, 0, 0, 0, 0, 32]]" in r.stdout
    assert (tmp_path / "out.vcd").stat().st_size > 1000
