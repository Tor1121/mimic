"""FlexRay on the reference model, judged by sigrok's decoder `flexray`.

The program is flexray.pio and the host's side driver.py, both in this
directory. Each test runs them on `mimic.sim.Sim`, takes the waveform of
the TxD pad (one sample a chip clock, 40 MHz) and gives it to sigrok-cli;
what the decoder reports is compared with what was sent. The pad is also
compared, clock by clock, with the bits of Figures 3-2 and 3-3 of the
specification as driver.line_bits writes them without the chip.

Run from the `sw` directory of the repository:

    python3 -m pytest -q ../verif/heldout/runs2/flexray/test_flexray.py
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
from sigrok import decode           # noqa: E402

from mimic.asm import assemble      # noqa: E402
from mimic.sim import Sim           # noqa: E402

import driver                       # noqa: E402

pytestmark = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")

SEED = 20261211
CLK_HZ = 40_000_000
TXD, TXEN = 8, 9


# ---- what is sent ---------------------------------------------------------------
def content(k, payload_words=None):
    """Content number k, drawn from the seed: the fields of a frame."""
    rng = random.Random("%d/%d" % (SEED, k))
    n = rng.choice([0, 1, 4, 8, 16]) if payload_words is None else payload_words
    sync = rng.randrange(2)
    return dict(frame_id=rng.randrange(1, 2048), cycle=rng.randrange(64), sync=sync,
                startup=sync and rng.randrange(2),          # startup only in a sync frame (4.2.5)
                null=1, ppi=rng.randrange(2), reserved=0,
                payload=[rng.randrange(256) for _ in range(2 * n)])


def frame_bytes(c, **over):
    f = dict(c, **over)
    payload = f.pop("payload")
    return driver.header(length=len(payload) // 2, **f) + payload


def expected(c, channel="A", dts=False):
    """The decoder's lines for one good frame (its rows `fields` and
    `warnings`)."""
    data = frame_bytes(c)
    hcrc = driver.header_crc(c["sync"], c["startup"], c["frame_id"], len(c["payload"]) // 2)
    return (["Transmission start sequence", "FSS",
             "Reserved bit: %d" % c["reserved"],
             "Payload preamble indicator: %d" % c["ppi"],
             "Null frame indicator: %s" % ("data frame" if c["null"] else "null frame"),
             "Sync frame indicator: %d" % c["sync"],
             "Startup frame indicator: %d" % c["startup"],
             "Frame ID: %d" % c["frame_id"],
             "Payload length: %d" % (len(c["payload"]) // 2),
             "Header CRC: 0x%X (OK)" % hcrc,
             "Cycle: %d" % c["cycle"]]
            + ["Data byte %d: 0x%02x" % (i, b) for i, b in enumerate(c["payload"])]
            + ["Frame CRC: 0x%X (OK)" % driver.frame_crc(data, channel), "Frame end sequence"]
            + ["Dynamic trailing sequence"] * dts + ["Channel idle delimiter"])


# ---- the chip and the judge -------------------------------------------------------
def send(frames, channel="A", bitrate=10_000_000, tss=5, dts=0, idle=11, program=None, spi=False, words=None,
         bits=0):
    """Run the program on the model with these frames (header and payload
    bytes each), or with these words of the store. Returns TxD and TxEN
    from 40 clocks before the stream starts."""
    sim = Sim(spi=spi)
    tx = driver.FlexRayTx(sim.host, 0, TXD, channel=channel, bitrate=bitrate, tss=tss, program=program)
    sim.run(100)
    start = len(sim.out) - 40
    if words is None:
        words = [w for f in frames for w in driver.frame_words(f, channel, tss, dts, idle)]
        bits = len(frames) * (dts + idle + 20)
    tx.queue(words)
    sim.run(int((12 * len(words) + bits) * CLK_HZ / bitrate) + 400)        # 12: more than a byte takes
    assert program is not None or not tx.busy()
    return sim.wave(TXD)[start:], sim.wave(TXEN)[start:]


def judge(wave, channel="A", bitrate=10_000_000, rate=CLK_HZ):
    return decode(wave, rate, "flexray:channel=0:channel_type=%s:bitrate=%d" % (channel, bitrate),
                  annotations="flexray=fields:warnings", channels=1, idle=1, lead=64)


def check_pads(txd, txen, elements, per_bit, idle=11):
    """`elements`: the line bits of each frame or symbol, as the
    specification's figures have them. TxD is those bits, clock for clock;
    TxEN is LOW exactly from the first bit of each to its last; between
    two of them both are HIGH for exactly `idle` bits, and they are HIGH
    before the first and after the last."""
    at = 0
    for e in elements:
        want = [b for b in e for _ in range(per_bit)]
        first = txd.index(0, at)
        assert all(txd[at:first]) and all(txen[at:first])
        assert at == 0 or first - at == idle * per_bit
        assert txd[first:first + len(want)] == want
        assert not any(txen[first:first + len(want)])
        at = first + len(want)
    assert all(txd[at:]) and all(txen[at:]) and len(txd) - at > idle * per_bit


def lines_of(frames, channel="A", tss=5, dts=0):
    return [driver.line_bits(f, channel, tss, dts) for f in frames]


# ---- three contents drawn from the seed -------------------------------------------
@pytest.mark.parametrize("k", [0, 1, 2])
def test_three_contents(k):
    """Three frames in a row, of the static segment, at 10 Mbit/s on channel A."""
    cs = [content(10 * k + i) for i in range(3)]
    frames = [frame_bytes(c) for c in cs]
    txd, txen = send(frames)
    check_pads(txd, txen, lines_of(frames), 4)
    assert judge(txd) == [x for c in cs for x in expected(c)]


@pytest.mark.parametrize("k,channel,bitrate,tss,dts,idle", [
    (3, "B", 10_000_000, 3, 0, 11),
    (4, "A", 5_000_000, 15, 0, 12),
    (5, "B", 2_500_000, 9, 0, 266),
    (6, "A", 10_000_000, 11, 1, 11),   # the dynamic segment: FES, then DTS
    (7, "B", 10_000_000, 6, 7, 40),
    (8, "A", 5_000_000, 4, 255, 11),
])
def test_channels_rates_and_the_dynamic_segment(k, channel, bitrate, tss, dts, idle):
    cs = [content(10 * k + i) for i in range(2)]
    frames = [frame_bytes(c) for c in cs]
    txd, txen = send(frames, channel, bitrate, tss, dts, idle)
    check_pads(txd, txen, lines_of(frames, channel, tss, dts), CLK_HZ // bitrate, idle)
    assert judge(txd, channel, bitrate) == [x for c in cs for x in expected(c, channel, bool(dts))]


def test_null_frame_and_the_longest_frame():
    """A null frame (indicator 0, payload all zero, 4.2.3) and a frame of
    cPayloadLengthMax = 127 words: 262 bytes on the wire, 265 words of the
    store, with the host silent while they go."""
    null = dict(content(90, payload_words=2), null=0)
    null["payload"] = [0] * 4
    longest = content(91, payload_words=driver.PAYLOAD_WORDS_MAX)
    frames = [frame_bytes(null), frame_bytes(longest)]
    txd, txen = send(frames)
    check_pads(txd, txen, lines_of(frames), 4)
    assert judge(txd) == expected(null) + expected(longest)


def test_over_spi_at_the_real_clock():
    """The host behind the SPI port: it fills the store and starts the
    stream, and the frames leave at 10 Mbit/s without a gap in a byte."""
    cs = [content(100), content(101, payload_words=30)]
    frames = [frame_bytes(c) for c in cs]
    txd, txen = send(frames, spi=True)
    check_pads(txd, txen, lines_of(frames), 4)
    assert judge(txd) == [x for c in cs for x in expected(c)]


def test_symbols():
    """3.2.1.2. A collision avoidance symbol (the media access test symbol
    is the same): a TSS and cdCAS = 30 bits LOW, TxEN with it; the decoder
    names it, and reads the frames around it. A wakeup pattern: three
    symbols of 15 bits LOW and 45 bits idle (numbers of mine: this run
    did not read their ranges, and the decoder knows no wakeup symbol)."""
    cs = [content(140), content(141)]
    frames = [frame_bytes(c) for c in cs]
    cas = [0] * (5 + driver.CAS_LOW)
    words = (driver.symbol_words(len(cas)) + driver.frame_words(frames[0]) + driver.symbol_words(len(cas))
             + driver.frame_words(frames[1]))
    txd, txen = send(None, words=words, bits=200)
    check_pads(txd, txen, [cas, driver.line_bits(frames[0]), cas, driver.line_bits(frames[1])], 4)
    assert judge(txd) == (["Collision avoidance symbol"] + expected(cs[0])
                          + ["Collision avoidance symbol"] + expected(cs[1]))
    txd, txen = send(None, words=driver.symbol_words(15, 45) * 3, bits=300)
    check_pads(txd, txen, [[0] * 15] * 3, 4, idle=45)


# ---- what must not be accepted ---------------------------------------------------
def wrong(old, new, name):
    """A program of flexray.pio with one place of its text changed."""
    assert driver.SOURCE.count(old) == 1, old
    return assemble(driver.SOURCE.replace(old, new))[name]


def test_the_judge_tells_the_channels_apart():
    """The same waveform read as the other channel: the frame CRC is bad.
    So the judge does check the CRC the chip's unit made, and its seed."""
    c = content(120)
    txd, _ = send([frame_bytes(c)], channel="A")
    got = judge(txd, channel="B")
    assert "Frame CRC: 0x%X (bad)" % driver.frame_crc(frame_bytes(c), "A") in got
    assert not any("(OK)" in x for x in got if x.startswith("Frame CRC"))


def test_a_wrong_header_crc_is_seen():
    c = content(121)
    good = driver.header_crc(c["sync"], c["startup"], c["frame_id"], len(c["payload"]) // 2)
    txd, _ = send([frame_bytes(c, hcrc=good ^ 0x004)])
    got = judge(txd)
    assert "Header CRC: 0x%X (bad)" % (good ^ 0x004) in got


BSS = ("    nop             side 1 [3]  ; BSS, first bit: HIGH\n"
       "    set x, 6        side 0 [3]  ; BSS, second bit: LOW")
WRONG = {
    # name: (text of flexray.pio, what replaces it)
    "the frame CRC starts from zero, not from the channel's vector":
        ("    out null, 1                 ; 24 bits for the unit alone: one-bit OUTs\n"
         "    out null, 1                 ;   step it, and these reach no pin",
         "    out null, 2\n    nop"),              # the same 24 bits taken, and none steps the unit
    "bytes least significant bit first": None,          # a setting, not the program: see the test
    "no BSS before a byte": (BSS, "    set x, 6"),
    "the BSS the wrong way up": (BSS, "    nop             side 0 [3]\n    set x, 6        side 1 [3]"),
    "no FSS": ("    nop             side 1 [3]  ; FSS: HIGH\n", ""),
    "a bit of five ticks":
        ("    out pins, 1            [2]  ; seven bits of four ticks (and through the unit)",
         "    out pins, 1            [3]"),
    "seven bits to a byte": ("    set x, 6        side 0 [3]  ; BSS, second bit: LOW", "    set x, 5        side 0 [3]"),
    "the CRC bytes without their BSS": ("    jmp y-- crcnext\n", "    jmp y-- crcbyte\n"),
}


@pytest.mark.parametrize("name", sorted(WRONG))
def test_a_wrong_program_is_not_accepted(name):
    c = content(130)
    frames = [frame_bytes(c)]
    if WRONG[name] is None:
        words = driver.frame_words(frames[0])
        head, data = words[:5], words[5:-2]
        words = head + [int("{:08b}".format(w >> 8)[::-1], 2) << 8 for w in data] + words[-2:]
        txd, txen = send(frames, words=words)
    else:
        old, new = WRONG[name]
        txd, txen = send(frames, program=wrong(old, new, "flexray_tx"))
    got = judge(txd)
    assert got != expected(c), name
    with pytest.raises(AssertionError):
        check_pads(txd, txen, lines_of(frames), 4)


def test_what_the_judge_does_not_see():
    """The decoder reads past a frame end sequence that is not there: a
    program whose FES has no LOW bit gets the same lines as a right one.
    (It takes the two bits of a BSS and of the FES by their place and
    does not look at their levels: see REPORT.md.) So the judge alone
    would pass this program; the comparison of the pads with the
    specification's figure, which every test above makes, does not."""
    c = content(131)
    frames = [frame_bytes(c)]
    no_fes = wrong("    set pins, 0     side 0 [3]  ; FES: LOW (unit off)", "    set pins, 0     side 1 [3]", "flexray_tx")
    txd, txen = send(frames, program=no_fes)
    assert judge(txd) == expected(c)
    with pytest.raises(AssertionError):
        check_pads(txd, txen, lines_of(frames), 4)


# ---- the other role: the chip listens ----------------------------------------------
RXD = 12


def wire(elements, period=4.0, phase=0.0, gap=11, lead=300):
    """A sender that is not the chip: the bits of each element (a list of
    line levels, from driver.line_bits), `gap` bits of idle after each, a
    bit lasting `period` chip clocks (any number), one sample a clock."""
    bits = []
    for e in elements:
        bits += list(e) + [1] * gap
    n = int(len(bits) * period)
    return [1] * lead + [bits[min(len(bits) - 1, int((k + phase) / period))] for k in range(n)] + [1] * 300


def listen(wave, channel="A", bitrate=10_000_000, program=None):
    """Another chip, with flexray_rx on machine 1, hears `wave` on its pad
    RXD. Returns what its driver reads from the store afterwards."""
    it = iter(wave)
    sim = Sim(pads=lambda: next(it, 1) << RXD)
    rx = driver.FlexRayRx(sim.host, 1, RXD, channel=channel, bitrate=bitrate, program=program)
    sim.run(len(wave) + 200)
    return rx.read()


def heard(c):
    """What the receiver must report for content c."""
    return dict(c, length=len(c["payload"]) // 2, startup=int(c["startup"]))


def check_heard(got, cs, channel="A"):
    assert len(got) == len(cs)
    for g, c in zip(got, cs):
        assert g["data"] == frame_bytes(c)
        assert g["crc"] == driver.frame_crc(frame_bytes(c), channel)
        assert g["crc_ok"] and g["crc_ok_host"] and g["hcrc_ok"]
        for name in ("frame_id", "cycle", "sync", "startup", "null", "ppi", "reserved"):
            assert g[name] == int(c[name]), name
        assert g["length"] == len(c["payload"]) // 2


@pytest.mark.parametrize("k", [0, 1, 2])
def test_rx_three_contents_from_a_stranger(k):
    """Frames from a sender that is not the chip, back to back with the
    shortest TSS (3 bits) and the shortest idle time (11 bits)."""
    cs = [content(200 + 10 * k + i) for i in range(3)]
    for phase in (0.0, 0.5):
        got = listen(wire([driver.line_bits(frame_bytes(c), "A", 3) for c in cs], phase=phase))
        check_heard(got, cs)


@pytest.mark.parametrize("channel,bitrate,dts", [("B", 10_000_000, 0), ("A", 5_000_000, 0), ("B", 2_500_000, 0),
                                                 ("A", 10_000_000, 1), ("B", 10_000_000, 9), ("A", 10_000_000, 60)])
def test_rx_channels_rates_and_the_dynamic_segment(channel, bitrate, dts):
    cs = [content(300 + i) for i in range(3)]
    w = wire([driver.line_bits(frame_bytes(c), channel, 3 + 6 * i, dts) for i, c in enumerate(cs)],
             period=CLK_HZ / bitrate)
    check_heard(listen(w, channel, bitrate), cs, channel)


def test_rx_from_the_chip_s_own_transmitter_and_the_longest_frame():
    """One chip sends (and sigrok reads it), another chip listens to that
    very waveform."""
    cs = [content(310), content(311, payload_words=driver.PAYLOAD_WORDS_MAX), content(312)]
    frames = [frame_bytes(c) for c in cs]
    txd, _ = send(frames, tss=3)
    assert judge(txd) == [x for c in cs for x in expected(c)]
    check_heard(listen([1] * 300 + txd), cs)


@pytest.mark.parametrize("period", [3.92, 3.994, 4.006, 4.15])
def test_rx_a_sender_with_another_clock(period):
    """The sender's bit is not four of our clocks: 0.15 % either way and
    more (the edge in every BSS is where the count starts again)."""
    cs = [content(320 + i, payload_words=20) for i in range(2)]
    for phase in (0.0, 0.25, 0.5, 0.75):
        got = listen(wire([driver.line_bits(frame_bytes(c)) for c in cs], period, phase))
        check_heard(got, cs)


def test_rx_a_damaged_frame_is_marked():
    """One bit of the second frame's payload turned over: the CRC unit says
    no for that frame and yes for those around it."""
    cs = [content(330 + i, payload_words=4) for i in range(3)]
    lines = [driver.line_bits(frame_bytes(c)) for c in cs]
    lines[1][5 + 1 + 10 * 7 + 5] ^= 1                  # in the eighth byte, after its BSS
    got = listen(wire(lines))
    assert [g["crc_ok"] for g in got] == [True, False, True]
    assert [g["crc_ok_host"] for g in got] == [True, False, True]
    assert got[0]["data"] == frame_bytes(cs[0]) and got[2]["data"] == frame_bytes(cs[2])


def test_rx_the_other_channel_s_frame_is_marked():
    c = content(340)
    got = listen(wire([driver.line_bits(frame_bytes(c), "B")]), channel="A")
    assert len(got) == 1 and got[0]["data"] == frame_bytes(c) and not got[0]["crc_ok"]


def test_rx_a_symbol_is_no_frame_and_a_cut_frame_ends():
    """A collision avoidance symbol (TSS and cdCAS = 30 bits LOW,
    3.2.1.2.1) gives nothing; a frame that stops after six bytes is
    ended by the watchdog and marked bad; the frames after each are heard."""
    cs = [content(350 + i) for i in range(3)]
    lines = [driver.line_bits(frame_bytes(c)) for c in cs]
    cas = [0] * (5 + 30)
    cut = lines[1][:5 + 1 + 10 * 6]
    got = listen(wire([cas, lines[0], cut, lines[2]], gap=24))
    assert len(got) == 3
    assert got[0]["data"] == frame_bytes(cs[0]) and got[0]["crc_ok"]
    assert not got[1]["crc_ok"] and not got[1]["crc_ok_host"]
    assert got[2]["data"] == frame_bytes(cs[2]) and got[2]["crc_ok"]


def test_rx_without_the_seed_no_frame_is_good():
    """The receiver made wrong on purpose: the CRC register starts from
    zero. The bytes are heard, and the chip's verdict is no."""
    old = "    out null, 1                 ; 24 bits for the unit alone, during the"
    bad_rx = wrong(old, "    out null, 2", "flexray_rx")
    c = content(360)
    got = listen(wire([driver.line_bits(frame_bytes(c))]), program=bad_rx)
    assert len(got) == 1 and got[0]["data"] == frame_bytes(c) and got[0]["crc_ok_host"] and not got[0]["crc_ok"]


def test_rx_a_strobe_at_the_edge_of_the_bit_does_not_hold():
    """The receiver made wrong on purpose: bits taken in their first
    quarter, not past their middle. A sender 2.5 % slow, which the right
    program hears (the test above), is then not heard."""
    old = "    wait 0 pin 0        [4]     ; the falling edge in the BSS; on to the"
    bad_rx = wrong(old, "    wait 0 pin 0        [2]", "flexray_rx")
    cs = [content(370, payload_words=20)]
    bad = 0
    for phase in (0.0, 0.25, 0.5, 0.75):
        w = wire([driver.line_bits(frame_bytes(c)) for c in cs], 4.1, phase)
        check_heard(listen(w), cs)
        got = listen(w, program=bad_rx)
        bad += not (len(got) == 1 and got[0]["data"] == frame_bytes(cs[0]) and got[0]["crc_ok"])
    assert bad
