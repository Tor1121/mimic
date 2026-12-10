"""TDM audio (Cirrus Logic AN301) on the reference model, judged by sigrok's
decoder `tdm_audio`.

The programs are in tdm_audio.pio and the host's side in driver.py, both in
this directory. Each test runs them on `mimic.sim.Sim`, takes the pads'
waveform (one sample a chip clock, 40 MHz) and gives SCLK, FSYNC and SDATA
to sigrok-cli; what the decoder reports is compared with what was sent.

Run from the `sw` directory of the repository:

    python3 -m pytest -q ../verif/heldout/runs/tdm_audio/test_tdm_audio.py
"""
import pathlib
import random
import sys

HERE = pathlib.Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
for _p in (str(SW / "tests"), str(SW), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pytest                       # noqa: E402

import sigrok                       # noqa: E402
from sigrok import decode, pack     # noqa: E402

from mimic import regs as R         # noqa: E402
from mimic.asm import assemble      # noqa: E402
from mimic.sim import Sim           # noqa: E402

import driver                       # noqa: E402

pytestmark = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")

SEED = 20261210
CLK_HZ = 40_000_000
SD, CK, FS = 8, 9, 10               # output pads: SDATA, SCLK, FSYNC
SOURCE = (HERE / "tdm_audio.pio").read_text()


# ---- what is sent ---------------------------------------------------------------
def content(k, channels, word, frames=4):
    """Content number k: `frames` frames of signed samples, drawn from the seed."""
    rng = random.Random("%d/%d" % (SEED, k))
    return [[rng.randrange(-(1 << (word - 1)), 1 << (word - 1)) for _ in range(channels)]
            for _ in range(frames)]


def blocks_of(frames, word, block):
    return [driver.block_of(s, word, block) for f in frames for s in f]


def expected(frames, word, block):
    """What the decoder must report: (channel number, the whole channel block)."""
    return [(i + 1, driver.block_of(s, word, block)) for f in frames for i, s in enumerate(f)]


# ---- the judge ------------------------------------------------------------------
def judge(sclk, fsync, sdata, channels, block, raw=False):
    """sigrok's decoder on the three wires, taking them when SCLK rises.
    Returns (channel number, value) for every line it prints."""
    lines = decode(pack(sclk, fsync, sdata), CLK_HZ,
                   "tdm_audio:clock=0:frame=1:data=2:bps=%d:channels=%d:edge=rising" % (block, channels),
                   channels=3)
    if raw:
        return lines
    out = []
    for x in lines:
        name, value = x.split(": ")
        assert name.startswith("Channel "), x
        out.append((int(name[8:]), int(value, 16)))
    return out


# ---- a reader and a sender of my own, written from AN301 ---------------------------
def edges(wave, to):
    return [i for i in range(1, len(wave)) if wave[i - 1] != to and wave[i] == to]


def read_tdm(sclk, fsync, sdata, block, fmt):
    """The wires are taken when SCLK rises. A frame starts at the rising
    edge of FSYNC: its first block with that edge (`aligned`, Figure 2) or
    one SCLK period after it (`delayed`, Figures 4 and 5). Returns the
    whole blocks of every frame that has any."""
    at = edges(sclk, 1)
    f, d = [fsync[i] for i in at], [sdata[i] for i in at]
    starts = [k + (fmt == "delayed") for k in range(len(at)) if f[k] and not (k and f[k - 1])]
    frames = []
    for a, b in zip(starts, starts[1:] + [len(at)]):
        bits = d[a:b]
        frames.append([int("".join(map(str, bits[i:i + block])), 2)
                       for i in range(0, len(bits) - block + 1, block)])
    return [f for f in frames if f]


def stranger(blocks, channels, block, fmt, period, high=1, lead=None, tail=6, skew=0):
    """A sender that is not the chip: SCLK, FSYNC and SDATA, one sample a
    chip clock, with an SCLK period of `period` chip clocks (any number).
    SDATA and FSYNC change when SCLK falls. `skew`: FSYNC that many chip
    clocks late (negative: early). `lead`: SCLK periods before the first
    frame (by default 400 chip clocks' worth: the chip is being set up)."""
    frame = channels * block
    lead = int(400 / period) + 2 if lead is None else lead
    d = [0] * lead + [(b >> (block - 1 - i)) & 1 for b in blocks for i in range(block)] + [0] * tail
    f = [0] * len(d)
    for s in range(lead, len(d) - tail + 1, frame):  # (and the pulse of the frame that would follow)
        a = s - (fmt == "delayed")
        f[a:a + high] = [1] * high
    ck, fs, sd = [], [], []
    k = 0
    while int(k / period + 0.5) < len(d):
        t = k / period                      # in SCLK periods: SCLK rises at whole numbers,
        c = int(t + 0.5)                    # and bit c is on the wire from c - 0.5 to c + 0.5
        ck.append(int(t % 1.0 < 0.5))
        fs.append(f[c])
        sd.append(d[c])
        k += 1
    if skew > 0:
        fs = [0] * skew + fs[:-skew]
    elif skew < 0:
        fs = fs[-skew:] + [0] * -skew
    return ck, fs, sd


# ---- the chip sends ---------------------------------------------------------------
def send(frames, channels=8, block=32, word=24, fmt="delayed", fsync_high=1, clkdiv=1, programs=None):
    sim = Sim()
    tx = driver.TdmTx(sim.host, 0, SD, CK, channels=channels, block=block, word=word, fmt=fmt,
                      fsync_high=fsync_high, clkdiv=clkdiv, programs=programs or driver.PROGRAMS)
    for f in frames:
        tx.send_frame(f)
    sim.run(int(9 * block * 2 * clkdiv) + 50)       # the queue holds eight blocks
    return sim


def wires(sim):
    return sim.wave(CK), sim.wave(FS), sim.wave(SD)


def check_shape(sim, channels, block, fsync_high, ticks):
    """What AN301 says of the wires, looked at directly. `ticks`: chip
    clocks in half an SCLK period."""
    ck, fs, sd = wires(sim)
    rises, falls = edges(ck, 1), edges(ck, 0)
    assert {b - a for a, b in zip(rises, rises[1:])} == {2 * ticks}        # an even clock ...
    assert {f - r for r, f in zip(rises, falls)} == {ticks}                # ... half of it high
    for w in (fs, sd):                                                     # both change while SCLK is low,
        assert all(ck[i] == 0 and ck[i - 1 + ticks] == 0 for i in edges(w, 0) + edges(w, 1))
        assert all(w[r - ticks] == w[r] == w[r + ticks - 1] for r in rises)   # and stand from fall to fall
    frame = channels * block * 2 * ticks
    starts = edges(fs, 1)
    assert {b - a for a, b in zip(starts, starts[1:])} == {frame}          # a frame is channels * block bits
    assert {f - r for r, f in zip(starts, edges(fs, 0))} == {fsync_high * 2 * ticks}


@pytest.mark.parametrize("k", [0, 1, 2])
def test_cirrus_format_at_20_mhz(k):
    """The format of AN301's Figures 4 to 6: eight channels, 32-bit blocks
    with a 24-bit sample at the top and eight zero bits, the first block
    one SCLK period after the rising edge of FSYNC. Divider 1: a bit is
    two chip clocks, SCLK is 20 MHz. Three contents from the seed."""
    frames = content(k, 8, 24)
    sim = send(frames)
    ck, fs, sd = wires(sim)
    assert judge(ck, fs, sd, 8, 32) == expected(frames, 24, 32)
    check_shape(sim, 8, 32, 1, ticks=1)
    got = read_tdm(ck, fs, sd, 32, "delayed")
    assert [b for f in got for b in f] == blocks_of(frames, 24, 32)
    assert [[driver.sample_of(b, 24, 32) for b in f] for f in got] == frames
    rises = edges(ck, 1)
    assert CLK_HZ / (rises[1] - rises[0]) == 20e6


def test_corner_samples():
    """Full scale either way, zero, and one bit at each end."""
    frames = [[-1 << 23, (1 << 23) - 1, 0, -1, 1, 1 << 22, 0x555555, -0x555556]] * 2
    sim = send(frames)
    assert judge(*wires(sim), 8, 32) == expected(frames, 24, 32)


SHAPES = [   # channels, block, sample, FSYNC high for, divider
    (4, 32, 24, 1, 1),
    (6, 32, 24, 32, 1),         # FSYNC one channel block wide
    (8, 32, 24, 128, 1),        # FSYNC half the frame: a converter as clock master (Figure 5)
    (8, 32, 32, 1, 2),          # the whole block used (the CS8421)
    (8, 16, 16, 1, 1),          # 16-bit blocks
    (8, 16, 16, 16, 3),
    (2, 32, 24, 2, 1),
    (4, 24, 20, 48, 1),         # 24-bit blocks (not Cirrus converters')
    (1, 32, 24, 30, 1),
]


@pytest.mark.parametrize("shape", SHAPES, ids=lambda s: "%dch-%dbit-%d-fs%d-div%d" % s)
@pytest.mark.parametrize("k", [0, 1, 2])
def test_other_frames(shape, k):
    channels, block, word, high, div = shape
    frames = content(k, channels, word)
    sim = send(frames, channels, block, word, fsync_high=high, clkdiv=div)
    assert judge(*wires(sim), channels, block) == expected(frames, word, block)
    check_shape(sim, channels, block, high, ticks=div)


def test_12_288_mhz_nearly():
    """AN301's example, 8 channels of 32 bits at 48 kHz, wants 12.288 MHz.
    From 40 MHz that is no whole divider: 1 + 161/256 gives 12.278 MHz
    (0.08% slow), with half periods of one and of two chip clocks."""
    frames = content(0, 8, 24)
    sim = send(frames, clkdiv=1 + 161 / 256)
    ck, fs, sd = wires(sim)
    assert judge(ck, fs, sd, 8, 32) == expected(frames, 24, 32)
    rises = edges(ck, 1)
    assert {b - a for a, b in zip(rises, rises[1:])} == {3, 4}
    mean = (rises[-1] - rises[0]) / (len(rises) - 1)
    assert abs(CLK_HZ / mean - 12.278e6) < 0.01e6


# ---- programs made wrong on purpose ------------------------------------------------
BIT_WITH_FSYNC = "    out pins, 1         side 0b10   ; the bit with FSYNC high\nreload:\n    mov x, y            side 0b11\n"
OTHER_BITS = "    out pins, 1         side 0b00   ; every other bit of the frame\n"
WRONG = {
    "no frame pulse": lambda s: s.replace(
        BIT_WITH_FSYNC, "    out pins, 1         side 0b00\nreload:\n    mov x, y            side 0b01\n"),
    "the bit with FSYNC is not shifted": lambda s: s.replace(
        BIT_WITH_FSYNC, "    nop                 side 0b10\nreload:\n    mov x, y            side 0b11\n"),
    "FSYNC stays high": lambda s: s.replace(
        OTHER_BITS, "    out pins, 1         side 0b10\n").replace(
        "    jmp x-- bitloop     side 0b01\n", "    jmp x-- bitloop     side 0b11\n"),
    "the data wire is never written": lambda s: s.replace(
        BIT_WITH_FSYNC, BIT_WITH_FSYNC.replace("out pins, 1 ", "out null, 1 ")).replace(
        OTHER_BITS, "    out null, 1         side 0b00\n"),
    "a frame one bit long": lambda s: s.replace(
        "    mov x, y            side 0b11\n", "    mov x, y            side 0b11\n    out pins, 1         side 0b00\n"
        "    nop                 side 0b01\n", 1),
}


@pytest.mark.parametrize("what", list(WRONG))
def test_a_wrong_program_is_not_accepted(what):
    """tdm_tx with one thing changed in its text. The decoder then does not
    report what was sent. (The same harness accepts the program as it is:
    the tests above, and the first lines here.)"""
    frames = content(0, 8, 24)
    right = assemble(SOURCE)
    assert judge(*wires(send(frames, programs=right)), 8, 32) == expected(frames, 24, 32)
    source = WRONG[what](SOURCE)
    assert source != SOURCE
    wrong = assemble(source)
    assert wrong["tdm_tx"].instructions != right["tdm_tx"].instructions
    assert judge(*wires(send(frames, programs=wrong)), 8, 32) != expected(frames, 24, 32)


def test_a_wrong_setting_is_not_accepted():
    """Least significant bit first: the same program, the shift direction wrong."""
    frames = content(0, 8, 24)
    sim = Sim()
    tx = driver.TdmTx(sim.host, 0, SD, CK)
    addr = R.sm_reg(0, R.SM_SHIFTCTRL)
    sim.host.set_enabled(1, False)
    sim.host.bus.write(addr, sim.host.bus.read(addr) | 1 << 19)        # OUT_SHIFTDIR: right
    sim.host.set_enabled(1)
    for f in frames:
        tx.send_frame([s << 8 for s in f])                              # (so that the bits are in the low end)
    sim.run(700)
    assert judge(*wires(sim), 8, 32) != expected(frames, 24, 32)


def test_the_generic_format_is_not_what_the_decoder_reads():
    """Entered at `aligned`, the first block starts with the rising edge of
    FSYNC (AN301's Figure 2). sigrok's decoder has no setting for that and
    reads every block one bit late, so this format is *not* judged by it:
    only my own reader says it is right."""
    frames = content(1, 8, 24)
    sim = send(frames, fmt="aligned")
    ck, fs, sd = wires(sim)
    assert judge(ck, fs, sd, 8, 32) != expected(frames, 24, 32)
    assert [b for f in read_tdm(ck, fs, sd, 32, "aligned") for b in f] == blocks_of(frames, 24, 32)
    assert [b for f in read_tdm(ck, fs, sd, 32, "delayed") for b in f] != blocks_of(frames, 24, 32)
    start = edges(fs, 1)[0]
    assert edges(ck, 1)[0] > start                  # FSYNC is up before the first bit is taken


# ---- the host's side -----------------------------------------------------------------
def test_a_slow_host_stretches_the_clock_and_loses_nothing():
    frames = content(2, 8, 24, frames=2)
    sim = Sim()
    tx = driver.TdmTx(sim.host, 0, SD, CK)
    tx.send_frame(frames[0])
    sim.run(800)                                     # the host is away between two frames
    tx.send_blocks([driver.block_of(s, 24, 32) for s in frames[1][:5]])
    sim.run(800)                                     # and in the middle of a frame
    tx.send_blocks([driver.block_of(s, 24, 32) for s in frames[1][5:]])
    sim.run(700)
    ck, fs, sd = wires(sim)
    assert judge(ck, fs, sd, 8, 32) == expected(frames, 24, 32)
    rises = edges(ck, 1)
    gaps = sorted(b - a for a, b in zip(rises, rises[1:]))
    assert gaps[-3] == 2 and gaps[-2] > 200 and gaps[-1] > 200      # SCLK stood still twice, low
    assert all(ck[i] == 0 for i in range(rises[-1] + 1, len(ck)))


def test_over_spi_unbroken_at_4_096_mhz():
    """Through the chip's SPI port at a 40 MHz clock and SPI at clk/8 (the
    fastest the port takes): eight channels of 32 bits at 16,000 frames a
    second, SCLK 4.096 MHz (divider 4 + 226/256, exact). A frame is one
    burst of 264 SPI bits, 2112 clocks of the 2500 a frame lasts, and one
    look at the queue's level costs 320 more: the stream is unbroken, with
    68 clocks a frame to spare. That is the limit of the host port, not
    of the program."""
    frames = content(0, 8, 24, frames=12)
    sim = Sim(spi=True, clk_per_bit=8)
    tx = driver.TdmTx(sim.host, 0, SD, CK, clkdiv=4 + 226 / 256)
    tx.play(frames, room=5)
    assert not tx.overran()
    sim.run(3200)
    ck, fs, sd = wires(sim)
    assert judge(ck, fs, sd, 8, 32) == expected(frames, 24, 32)
    rises = edges(ck, 1)[1:]                         # (the first is the period FSYNC leads by; then
    #                                                    the machine waits for the first block)
    assert {b - a for a, b in zip(rises, rises[1:])} == {9, 10}     # from there never a pause
    starts = edges(fs, 1)
    assert len(starts) == 13                         # (the thirteenth: the pulse of the frame to come)
    assert {b - a for a, b in zip(starts[1:], starts[2:])} == {2500}    # 16,000 frames a second, exactly
    assert len(rises) == 12 * 256
    assert abs(CLK_HZ / ((rises[-1] - rises[0]) / (len(rises) - 1)) - 4.096e6) < 2e3   # (ends on a 9 or a 10)


def test_over_spi_unbroken_at_48_khz_two_channels():
    """48,000 frames a second through the SPI port: two channels of 32
    bits, SCLK 3.072 MHz (divider 6 + 131/256: 3.0714 MHz, 0.02% slow).
    Three frames to a burst: 1920 clocks of the 2500 they last."""
    frames = content(1, 2, 24, frames=30)
    sim = Sim(spi=True, clk_per_bit=8)
    tx = driver.TdmTx(sim.host, 0, SD, CK, channels=2, clkdiv=6 + 131 / 256)
    tx.play(frames, room=2, burst=3)
    assert not tx.overran()
    sim.run(3000)
    ck, fs, sd = wires(sim)
    assert judge(ck, fs, sd, 2, 32) == expected(frames, 24, 32)
    rises = edges(ck, 1)[1:]
    assert len(rises) == 30 * 64
    assert {b - a for a, b in zip(rises, rises[1:])} == {13, 14}    # never a pause
    assert abs(CLK_HZ / ((rises[-1] - rises[0]) / (len(rises) - 1)) / 64 - 48000) < 30


def test_over_spi_a_frame_in_one_piece_at_20_mhz():
    """Through SPI the host cannot keep 20 MHz fed (5 Mbit/s is all the
    port carries). What it can do: queue a whole frame of eight blocks
    while the machine is stopped, and let it go. Each frame is then
    unbroken at 20 MHz, with SCLK standing still between frames."""
    frames = content(1, 8, 24, frames=3)
    sim = Sim(spi=True, clk_per_bit=8)
    tx = driver.TdmTx(sim.host, 0, SD, CK)
    tx.play(frames, hold=True)
    assert not tx.overran()
    sim.run(700)
    ck, fs, sd = wires(sim)
    assert judge(ck, fs, sd, 8, 32) == expected(frames, 24, 32)
    rises = edges(ck, 1)
    gaps = [b - a for a, b in zip(rises, rises[1:])]
    assert len(rises) == 3 * 256 + 1                 # (one more: the period FSYNC leads by)
    pauses = [i for i, g in enumerate(gaps) if g != 2]
    assert pauses == [0, 256, 512]                   # between the FSYNC pulse and the first bit of a frame


# ---- the second role: somebody else sends, the chip listens ---------------------------
def listen(ck, fs, sd, channels, block, fmt, spi=False):
    wave = [d | c << 1 | f << 2 for c, f, d in zip(ck, fs, sd)]
    sim = Sim(pads=lambda: wave[min(len(sim.out), len(wave) - 1)], spi=spi)
    rx = driver.TdmRx(sim.host, 1, 0, channels=channels, block=block, word=block, fmt=fmt)
    assert len(sim.out) < 300 * (65 if spi else 1)   # (set up before the stranger's first frame)
    got = []
    while len(sim.out) < len(wave) + 40:
        got += rx.blocks()
        sim.run(8)
    got += rx.blocks() + rx.blocks()                 # (what came during the last look)
    assert not rx.lost()
    return got


@pytest.mark.parametrize("fmt", ["delayed", "aligned"])
@pytest.mark.parametrize("period,skew", [(6, 0), (6.5104, 0), (7.3, 0), (13.02, 2), (13.02, -2), (40, 5), (40, -5)])
def test_receiver_hears_a_stranger(fmt, period, skew):
    """The chip as the receiver of a sender on another clock (6.5104 chip
    clocks: 6.144 MHz, four channels of 32 bits at 48 kHz), with FSYNC a
    little late or early against SCLK."""
    channels, block = 4, 32
    blocks = blocks_of(content(0, channels, block, frames=5), block, block)
    ck, fs, sd = stranger(blocks, channels, block, fmt, period, skew=skew)
    if fmt == "delayed":                             # (the stranger is a sender the decoder accepts, too)
        assert [v for _, v in judge(ck, fs, sd, channels, block)] == blocks
    assert listen(ck, fs, sd, channels, block, fmt) == blocks


@pytest.mark.parametrize("fmt", ["delayed", "aligned"])
@pytest.mark.parametrize("shape", [(8, 32, 1), (8, 32, 128), (8, 16, 16), (2, 24, 1)], ids=str)
def test_receiver_hears_a_stranger_other_frames(fmt, shape):
    channels, block, high = shape
    blocks = blocks_of(content(1, channels, block, frames=4), block, block)
    ck, fs, sd = stranger(blocks, channels, block, fmt, 8.14, high=high)
    assert listen(ck, fs, sd, channels, block, fmt) == blocks


def test_receiver_over_spi_at_2_048_mhz():
    """The receiver read through the SPI port (clk/8): four channels of 32
    bits at 16,000 frames a second, SCLK 2.048 MHz, twelve frames, none
    lost. A block comes every 625 chip clocks; a look at the level and a
    burst of up to four words take 1408 at the most."""
    channels, block = 4, 32
    blocks = blocks_of(content(2, channels, block, frames=12), block, block)
    period = CLK_HZ / 2.048e6
    ck, fs, sd = stranger(blocks, channels, block, "delayed", period, lead=int(20000 / period))
    assert [v for _, v in judge(ck, fs, sd, channels, block)] == blocks
    assert listen(ck, fs, sd, channels, block, "delayed", spi=True) == blocks


@pytest.mark.parametrize("fmt", ["delayed", "aligned"])
@pytest.mark.parametrize("div", [2.5, 3])
def test_receiver_hears_the_chips_own_sender(fmt, div):
    """Two machines of one chip, the pads joined inside (SYSCFG.LOOPBACK):
    machine 0 sends what the decoder reads, machine 1 receives it. SCLK is
    a fifth (8 MHz) and a sixth (6.67 MHz) of the chip's clock."""
    frames = content(2, 8, 24, frames=3)
    sim = Sim()
    sim.host.bus.write(R.SYSCFG, 1)
    rx = driver.TdmRx(sim.host, 1, SD, fmt=fmt)
    tx = driver.TdmTx(sim.host, 0, SD, CK, fmt=fmt, clkdiv=div)
    got = []
    for s in [s for f in frames for s in f]:
        tx.send_blocks([driver.block_of(s, 24, 32)])
        got += rx.samples()
    for _ in range(300):
        sim.run(10)
        got += rx.samples()
    assert got == [s for f in frames for s in f]
    if fmt == "delayed":
        assert judge(*wires(sim), 8, 32) == expected(frames, 24, 32)


# ---- a third role: somebody else makes the clocks, the chip sends ----------------------
OUT = 12


@pytest.mark.parametrize("k", [0, 1, 2])
@pytest.mark.parametrize("period,skew", [(10, 0), (13.02, 0), (13.02, 2), (13.02, -2), (40, -6)])
def test_sender_on_a_strangers_clocks(period, skew, k):
    """The stranger makes SCLK and FSYNC (and sends zeros); the chip puts
    its blocks on another data wire. The decoder gets the stranger's two
    clocks and the chip's data."""
    channels, block, word = 4, 32, 24
    frames = content(k, channels, word, frames=4)
    ck, fs, _ = stranger([0] * (len(frames) + 1) * channels, channels, block, "delayed", period, skew=skew)
    wave = [c << 1 | f << 2 for c, f in zip(ck, fs)]
    sim = Sim(pads=lambda: wave[min(len(sim.out), len(wave) - 1)])
    tx = driver.TdmTxSlave(sim.host, 2, OUT, 1, channels=channels, block=block, word=word)
    todo = list(frames)
    while len(sim.out) < len(wave):
        if todo and sim.host.tx_level(2) <= 8 - channels:
            tx.send_frame(todo.pop(0))
        sim.run(8)
    got = judge(ck, fs, sim.wave(OUT)[:len(wave)], channels, block)
    assert got[:len(frames) * channels] == expected(frames, word, block)


if __name__ == "__main__":
    # what the decoder prints for the first content, as sigrok-cli gives it
    frames = content(0, 8, 24)
    for line in judge(*wires(send(frames)), 8, 32, raw=True):
        print(line)
