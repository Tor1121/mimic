"""After the held-out round: the audio stream that could not be kept fed.

The round's `tdm_audio` session wrote a sender for TDM audio (Cirrus Logic
AN301) that sigrok's decoder accepted, and reported one limit: AN301's own
example, eight channels of 32 bits at 48,000 frames a second, is 12.288
Mbit/s, and the SPI port carried 5 (verif/heldout/runs/tdm_audio/REPORT.md,
point 1). Unbroken through the port it showed a third of that rate.

Here the session's program and its driver's set-up are used as they are
(nothing in that directory is changed), at the full rate, with the host
behind the SPI port. The host does what a host with a timer does: it sends
one frame of eight words in one transaction every frame period, and never
asks how full the queue is. On one line the stream has pauses, at either
speed the port takes writes. On four lines (SYSCFG.HOSTNIB_W) it has none,
no word is lost, and sigrok's decoder reads every sample that was sent.

This is the reference model behind the model of the port, as in the round.
That the Verilog takes FIFO data on four lines is the proof's and the
whole-chip test's business (docs/registers.md, "SPI framing")."""
import importlib.util
import pathlib
import random

import pytest

import sigrok
from sigrok import decode, pack

from mimic import regs as R
from mimic.sim import Sim

RUN = pathlib.Path(__file__).resolve().parents[2] / "verif" / "heldout" / "runs" / "tdm_audio"
_spec = importlib.util.spec_from_file_location("heldout_tdm_audio_driver", RUN / "driver.py")
driver = importlib.util.module_from_spec(_spec)          # the session's driver, unchanged, under a name of its own
_spec.loader.exec_module(driver)

pytestmark = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")

CLK_HZ = 40_000_000
SD, CK, FS = 8, 9, 10               # output pads: SDATA, SCLK, FSYNC
DIVIDER = 1 + 161 / 256             # SCLK 12.278 MHz, the nearest to 12.288 from 40 MHz (the session's choice)
FRAME = 834                         # clocks to a frame: 256 bits of two ticks at that divider
FRAMES = 40
W = 1 << R.SYSCFG_HOSTNIB_W_LSB
OFF = 1 << R.SYSCFG_HOSTFILT_OFF_LSB


def content():
    rng = random.Random("held-out follow-up")
    return [[rng.randrange(-(1 << 23), 1 << 23) for _ in range(8)] for _ in range(FRAMES)]


def edges(wave, to):
    return [i for i in range(1, len(wave)) if wave[i - 1] != to and wave[i] == to]


def play(four_lines, write_clk_per_bit):
    """The stream through the port. Returns the simulation, the sender and
    the distances between SCLK's rising edges (after the first, which is
    the period FSYNC leads by, as in the session's own tests)."""
    frames = content()
    sim = Sim(spi=True, clk_per_bit=8, write_clk_per_bit=write_clk_per_bit)
    # writes at a quarter of the clock are for a port with its spike filter off
    sim.bus.write(R.SYSCFG, (W if four_lines else 0) | (OFF if write_clk_per_bit == 4 else 0))
    tx = driver.TdmTx(sim.host, 0, SD, CK, clkdiv=DIVIDER)
    txf = R.sm_reg(0, R.SM_TXF)

    def words(frame):
        return [driver.block_of(s, 24, 32) for s in frame]
    sim.host.set_enabled(1 << 0, False)
    sim.bus.write_stream(txf, words(frames[0]))          # one frame in hand before the machine runs
    sim.host.set_enabled(1 << 0)
    t0 = len(sim.out)
    for k, frame in enumerate(frames[1:], 1):
        wait = t0 + k * FRAME - 400 - len(sim.out)       # the host's timer: 400 clocks before the frame is due
        if wait > 0:
            sim.run(wait)
        sim.bus.write_stream(txf, words(frame))
    lost = tx.overran()
    sim.run(1200)
    rises = edges(sim.wave(CK), 1)[1:]
    return sim, lost, sorted({b - a for a, b in zip(rises, rises[1:])}), frames


@pytest.mark.parametrize("write_clk_per_bit", (None, 6, 4))
def test_on_four_lines_the_full_rate_stream_is_unbroken(write_clk_per_bit):
    sim, lost, gaps, frames = play(True, write_clk_per_bit)
    assert not lost
    assert gaps == [3, 4]                                # SCLK never pauses: every period is 3 or 4 clocks
    ck, fs, sd = sim.wave(CK), sim.wave(FS), sim.wave(SD)
    rises = edges(ck, 1)[1:]
    assert len(rises) == FRAMES * 256
    assert abs(CLK_HZ / ((rises[-1] - rises[0]) / (len(rises) - 1)) / 256 - 48000) < 100   # 47,962 frames a second
    lines = decode(pack(ck, fs, sd), CLK_HZ, "tdm_audio:clock=0:frame=1:data=2:bps=32:channels=8:edge=rising",
                   channels=3)
    got = [(int(name[8:]), int(value, 16)) for name, value in (x.split(": ") for x in lines)]
    assert got == [(i + 1, driver.block_of(s, 24, 32)) for f in frames for i, s in enumerate(f)]


@pytest.mark.parametrize("write_clk_per_bit", (None, 6, 4))
def test_on_one_line_the_same_host_cannot_keep_it_fed(write_clk_per_bit):
    """A frame of eight words is 2,128 clocks of SPI at an eighth of the
    clock, 1,596 at a sixth and 1,064 at a quarter; the frame lasts 834. SCLK stops while the
    machine waits for the next word."""
    sim, lost, gaps, frames = play(False, write_clk_per_bit)
    assert max(gaps) > 20
