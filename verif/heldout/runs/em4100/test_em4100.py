"""EM4100 on the reference model, judged by sigrok's `em4100` decoder.

Run from the `sw` directory of the repository, with the judge of the round:

    export SIGROKDECODE_DIR=/tmp/sigrok_src/lsd/decoders LD_LIBRARY_PATH=/tmp/sigrok_judge
    cd sw && python3 -m pytest -q ../verif/heldout/runs/em4100/test_em4100.py

What is compared. A card's content is ten 4-bit values drawn from a seed.
The driver makes the 64 bits of the data sheet's memory array from them
(header, row parities, column parities, stop bit), the program sends them
round and round from the machine's own registers, and the pad's waveform,
one sample a clock at 40 MHz, goes to sigrok-cli. The decoder prints every
bit, every field, every parity verdict and, for a frame it accepts whole,
a line `Tag:` with the ten values. The test builds the lines one frame
must give from the content alone and requires the decoder's output to be
exactly those lines, frame after frame, from its first `Tag:` on.

(Before its first `Tag:` the decoder is finding its place in a stream that
has no start: what it prints there depends on how long the pad rested
before the first bit, and is not looked at.)

The model runs some 40,000 clocks a second and a card at 125 kHz and 64
periods a bit lasts 1.3 million, so the runs at the data sheet's rates are
kept to a little over twice round the card, and the many small questions
are put to the same programs with a short tick (see "quick runs"). The
whole file takes four to nine minutes, by how busy the computer is; where
a command may not last ten, run it in two:

    python3 -m pytest -q -s <this file> -k "not usual_rate"
    python3 -m pytest -q -s <this file> -k usual_rate
"""
import os
import pathlib
import random
import sys
from itertools import groupby

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[3]
for p in (ROOT / "sw", ROOT / "sw" / "tests", HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
if "SIGROKDECODE_DIR" not in os.environ and os.path.isdir("/tmp/sigrok_src/lsd/decoders"):
    os.environ["SIGROKDECODE_DIR"] = "/tmp/sigrok_src/lsd/decoders"      # the round's pinned decoders
    os.environ["LD_LIBRARY_PATH"] = "/tmp/sigrok_judge"

import pytest

import sigrok
from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode

import driver

pytestmark = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")

SOURCE = (HERE / "em4100.pio").read_text()
PROGS = assemble(SOURCE)
CLK = 40_000_000
SEED = 4100
PIN = 13                                          # an output pad (uo_out[5]); any pad will do


def cards(seed=SEED, n=3):
    rng = random.Random(seed)
    return [[rng.randrange(16) for _ in range(10)] for _ in range(n)]


def expected(nibbles):
    """What the decoder prints for one whole frame with this content, from
    the data sheet's memory array and nothing else."""
    bits = driver.frame(nibbles)
    lines = ["1"] * 9 + ["Header"]
    for row, n in enumerate(nibbles):
        lines += map(str, bits[9 + 5 * row:14 + 5 * row])
        lines += ["%s: %X" % ("Version/customer" if row < 2 else "Data", n), "Row parity: OK"]
    lines += map(str, bits[59:])
    lines += ["Stop bit"] + ["Column parity %d: OK" % k for k in (1, 2, 3, 4)]
    lines += ["Tag: " + "".join("%X" % n for n in nibbles)]
    return lines


def frames_after_first_tag(out, nibbles):
    """How many whole frames the decoder printed after its first `Tag:`
    line, having checked that the frame that ends with that line, and
    everything after it, is this card's frame line for line: every bit,
    every field, every parity verdict."""
    tag = "Tag: " + "".join("%X" % n for n in nibbles)
    assert tag in out, "the decoder accepted no frame: " + " ".join(out[:80])
    want = expected(nibbles)
    at = out.index(tag) + 1
    assert out[at - len(want):at] == want
    assert not any(x.startswith("Tag") for x in out[:at - 1])
    rest = out[at:]
    whole = len(rest) // len(want)
    assert rest == (want * (whole + 1))[:len(rest)]
    return whole


def show(sim, card, nibbles=None, bits=None, frames=3.3, clocks_per_bit=None):
    """Present a card and return the pad's waveform from the moment the
    host has written its two words: the pad is then still at rest."""
    if bits is None:
        card.present(nibbles)
    else:
        card.present_bits(bits)
    start = len(sim.out)
    sim.run(int(clocks_per_bit * 64 * frames))
    return sim.line(PIN)[start:]


def tag_on(sim, source=SOURCE, name="em4100_tag", **settings):
    prog = assemble(source)[name]
    return driver.Em4100Tag(sim.host, 0, prog, PIN, CLK, **settings)


# ---- the three cards ------------------------------------------------------------
def test_three_cards_at_the_fastest_rate_of_the_data_sheet():
    """A field of 150 kHz and 32 periods a bit: 4,687.5 bits a second, the
    fastest the data sheet has for the Manchester version. One machine,
    one card after another without loading anything again.

    In the same run machine 1 is the reader (em4100_reader), listening to
    the card's pad through a wire, and machine 2 makes a field of 150 kHz
    on pad 12 (em4100_field): the other side, at the same rate."""
    b = {}
    sim = b["sim"] = Sim(pads=lambda: ((b["sim"].out[-1] >> PIN) & 1) << RX if b["sim"].out else 0)
    card = tag_on(sim, coil_hz=150_000, periods_per_bit=32)
    reader = driver.Em4100Reader(sim.host, 1, PROGS["em4100_reader"], RX, CLK, coil_hz=150_000, periods_per_bit=32)
    driver.Em4100Field(sim.host, 2, PROGS["em4100_field"], 12, CLK, coil_hz=150_000)
    printed = []
    for nibbles in cards():
        reader.forget()
        wave = show(sim, card, nibbles=nibbles, clocks_per_bit=CLK * 32 / 150_000, frames=2.1)
        out = decode(wave, CLK, "em4100:data=0:coilfreq=150000:datarate=32", channels=1)
        frames_after_first_tag(out, nibbles)                 # the second time round: see the top of the file
        printed.append([x for x in out if x.startswith("Tag")])
        halves = {n for _, n in runs(wave)[1:-1]}
        assert halves <= {4266, 4267, 8533, 8534}            # 16 and 32 periods of 150 kHz, to the clock
        got = reader.cards()                                 # the reader, too: the second time round, and the
        assert got in ([nibbles], [nibbles, nibbles])        # first if its hunt happened to begin on a true middle
    print(printed)
    field = [n for _, n in runs(sim.line(12)[-200_000:])[1:-1]]
    assert set(field) <= {133, 134} and abs(sum(field) / len(field) - CLK / 300_000) < 0.01


def test_one_card_at_the_usual_rate():
    """125 kHz and 64 periods a bit: 1,953 bits a second, 512 microseconds a
    bit. Every half bit is 10,240 clocks to the clock, also where the two
    halves of the card change places and where the card begins again."""
    sim = Sim()
    card = tag_on(sim)
    nibbles = cards(SEED + 1, 1)[0]
    wave = show(sim, card, nibbles=nibbles, clocks_per_bit=20480, frames=2.1)
    out = decode(wave, CLK, "em4100:data=0", channels=1)     # the decoder's own settings: 125 kHz, 64, active-high
    frames_after_first_tag(out, nibbles)
    print([x for x in out if x.startswith("Tag")])
    assert {n for _, n in runs(wave)[1:-1]} == {10240, 20480}
    assert manchester(wave, 10240)[:128] == driver.frame(nibbles) * 2      # every bit of both times round
    # and the host said nothing after the two words: the FIFOs are empty, no flag is up
    assert sim.host.tx_empty(0) and sim.host.rx_empty(0)


def runs(wave):
    return [(v, len(list(g))) for v, g in groupby(wave)]


def manchester(wave, half):
    """The bits of a waveform by the rule of em4100.pio, with no decoder:
    a 1 is high then low. From the first rise."""
    wave = wave[wave.index(1):]
    return [1 if wave[k + half // 2] else 0 for k in range(0, len(wave) - 2 * half, 2 * half)
            if wave[k + half // 2] != wave[k + half + half // 2]]


# ---- quick runs: the same program with a tick of four clocks -----------------------
# The program does not know how long a tick is. With a divider of 4 a bit is
# 64 clocks and a card 4,096, and the decoder is told a field of 40 MHz so that
# 64 periods are those 64 clocks. This is not a rate of the data sheet; it makes
# the many runs below cost seconds.
QUICK = dict(div=4)
QUICK_DECODER = "em4100:data=0:coilfreq=%d" % CLK


def quick(source=SOURCE, nibbles=None, bits=None, decoder=QUICK_DECODER, frames=4.3, **settings):
    sim = Sim()
    card = tag_on(sim, source, **dict(QUICK, **settings))
    wave = show(sim, card, bits=bits, nibbles=nibbles, clocks_per_bit=64, frames=frames)
    return decode(wave, CLK, decoder, channels=1), wave


def test_quick_run_is_a_fair_stand_in():
    for nibbles in cards(SEED + 2, 8):
        out, _ = quick(nibbles=nibbles)
        assert frames_after_first_tag(out, nibbles) >= 2


WRONG_PROGRAMS = {
    # a 0 sent with the levels of a 1
    "nought_like_one": [("nop             side 0 [7]  ; a 0", "nop             side 1 [7]  ; a 0"),
                        ("nop             side 1 [1]  ; ... then high", "nop             side 0 [1]  ; ... then high")],
    # no change in the middle of a 0
    "nought_without_its_change": [("nop             side 1 [1]  ; ... then high", "nop             side 0 [1]  ; ... then high")],
    # the two halves of the card never change places: the first 32 bits for ever
    "first_half_for_ever": [("    mov isr, x                  ; ... the half just sent waits ...\n", "")],
}


@pytest.mark.parametrize("name", sorted(WRONG_PROGRAMS))
def test_a_wrong_program_is_not_accepted(name):
    head, mark, tail = SOURCE.partition("; ---- Bi-phase")
    for old, new in WRONG_PROGRAMS[name]:
        assert old in head, old
        head = head.replace(old, new)
    nibbles = cards()[0]
    out, _ = quick(head + mark + tail, nibbles=nibbles)
    assert not any(x.startswith("Tag") for x in out), out
    good, _ = quick(nibbles=nibbles)                         # the right program, same card, same settings
    assert frames_after_first_tag(good, nibbles) >= 2


def test_what_the_judge_does_not_see():
    """The decoder is generous about time: second halves half as long again
    (a bit of twenty ticks, told to the decoder as sixteen) are read as the
    same card. So the judge's word says nothing about the lengths, and the
    tests above measure them to the clock themselves; that measure catches
    this program."""
    head, mark, tail = SOURCE.partition("; ---- Bi-phase")
    for old, new in [("jmp tail        side 0 [1]", "jmp tail        side 0 [5]"),
                     ("nop             side 1 [1]", "nop             side 1 [5]")]:
        assert old in head
        head = head.replace(old, new)
    nibbles = cards()[0]
    out, wave = quick(head + mark + tail, nibbles=nibbles, frames=5.4)
    assert any(x.startswith("Tag") for x in out)                        # accepted by sigrok ...
    assert {n for _, n in runs(wave)[1:-1]} != {32, 64}                 # ... and not by the count of clocks
    _, wave = quick(nibbles=nibbles)
    assert {n for _, n in runs(wave)[1:-1]} == {32, 64}


def test_wrong_settings_and_wrong_cards_are_not_accepted():
    nibbles = cards()[0]
    tag = "Tag: " + "".join("%X" % n for n in nibbles)
    # the OSR shifting right: each half of the card last bit first
    sim = Sim()
    card = tag_on(sim, **QUICK)
    from mimic import regs as R
    addr = R.sm_reg(0, R.SM_SHIFTCTRL)
    sim.host.bus.write(addr, sim.host.bus.read(addr) | 1 << R.SHIFTCTRL_OUT_SHIFTDIR_LSB)
    out = decode(show(sim, card, nibbles=nibbles, clocks_per_bit=64, frames=4.3), CLK, QUICK_DECODER, channels=1)
    assert tag not in out
    # the pad turned over: every bit reads as its opposite, unless the decoder is told
    out, _ = quick(nibbles=nibbles, invert=True)
    assert not any(x.startswith("Tag") for x in out)
    out, _ = quick(nibbles=nibbles, invert=True, decoder=QUICK_DECODER + ":polarity=active-low")
    assert frames_after_first_tag(out, nibbles) >= 2
    # twice too fast for what the decoder was told
    out, _ = quick(nibbles=nibbles, div=2, frames=8.6)
    assert not any(x.startswith("Tag") for x in out)
    # a card with one bit changed and its parities left: the decoder says which parity, and gives no tag
    bits = driver.frame(nibbles)
    bits[9 + 5 * 4 + 2] ^= 1                                 # row 4, column 2
    out, _ = quick(bits=bits)
    assert not any(x.startswith("Tag") for x in out)
    assert "Row parity: ERROR" in out and "Column parity 3: ERROR" in out
    # a card without its stop bit
    bits = driver.frame(nibbles)
    bits[63] = 1
    out, _ = quick(bits=bits)
    assert not any(x.startswith("Tag") for x in out)


def test_the_program_at_one_clock_a_tick():
    """The program's own limit: a tick of one clock, sixteen clocks a bit,
    2.5 million bits a second from a 40 MHz clock. Far outside the data
    sheet (whose fastest bit is 213 microseconds); it shows that nothing in
    the program depends on a slow tick."""
    for nibbles in cards(SEED + 3, 3):
        out, wave = quick(nibbles=nibbles, div=1, decoder="em4100:data=0:coilfreq=%d" % (4 * CLK), frames=17.3)
        assert frames_after_first_tag(out, nibbles) >= 10
        assert {n for _, n in runs(wave)[1:-1]} == {8, 16}


# ---- the bi-phase version: no judge ------------------------------------------------
def biphase(wave, half):
    """Bits by the data sheet's rule: a change where every bit begins; a 0
    changes again in its middle, a 1 does not."""
    bits, lengths = [], [n for _, n in runs(wave)[1:-1]]
    while lengths:
        n = lengths.pop(0)
        if n == 2 * half:
            bits.append(1)
        else:
            assert n == half and (not lengths or lengths.pop(0) == half)
            bits.append(0)
    return bits


def test_biphase_by_the_rule_of_the_data_sheet():
    """sigrok's decoder has no setting for bi-phase and reads this as bad
    Manchester, so the only check is the data sheet's sentence, applied by
    the function above. The pad must be a bidirectional one: the program
    reads back what it drives."""
    pin = 3
    bench = {}
    sim = bench["sim"] = Sim(pads=lambda: bench["sim"].out[-1] & bench["sim"].oe[-1] if bench["sim"].out else 0)
    card = driver.Em4100Tag(sim.host, 1, PROGS["em4100_biphase"], pin, CLK, biphase=True, div=4)
    for nibbles in cards():
        card.present(nibbles)
        start = len(sim.out)
        sim.run(64 * 64 * 3)
        wave = sim.line(pin)[start:]
        got = biphase(wave, 32)
        assert len(got) >= 180 and got == (driver.frame(nibbles) * 3)[:len(got)]
        out = decode(wave, CLK, QUICK_DECODER, channels=1)
        assert not any(x.startswith("Tag") for x in out)     # the judge does not take it for Manchester


# ---- the other side: a reader (no judge: sigrok decodes, it does not read cards) ------
RX = 2                                            # the pad the reader listens on


def bench_with_reader(tag_div=4, reader_div=2, reader_source=SOURCE, invert=False, **tag_settings):
    """Machine 0 is the card on pad PIN, machine 1 the reader on pad RX, and
    a wire from one pad to the other (in place of two coils and a
    demodulator)."""
    b = {}
    sim = b["sim"] = Sim(pads=lambda: ((b["sim"].out[-1] >> PIN) & 1) << RX if b["sim"].out else 0)
    card = tag_on(sim, div=tag_div, **tag_settings)
    reader = driver.Em4100Reader(sim.host, 1, assemble(reader_source)["em4100_reader"], RX, CLK,
                                 div=reader_div, invert=invert)
    return sim, card, reader


def test_reader_reads_the_cards_the_judge_accepts():
    sim, card, reader = bench_with_reader()
    for nibbles in cards():
        card.present(nibbles)
        start = len(sim.out)
        assert reader.read(lambda: sim.run(4096)) == nibbles
        sim.run(3 * 4096)
        out = decode(sim.line(PIN)[start:], CLK, QUICK_DECODER, channels=1)
        assert frames_after_first_tag(out, nibbles) >= 1              # the very waveform the reader read
    # every card of a long stay is read, none twice and none in pieces
    reader.forget()
    for _ in range(6):
        sim.run(4096)
        got = reader.cards()
        assert got in ([nibbles], [])
    # the card leaves in the middle of its bits: nothing more comes, and nothing half
    sim.run(1000)
    reader.cards()
    card.remove()
    sim.run(3 * 4096)
    assert reader.cards() == [] and sim.host.rx_level(1) == 0
    assert sim.host.bus.read(0x02) >> 28 & 2                           # FDEBUG.WDT of machine 1: the watchdog saw it go
    other = cards(SEED + 5, 1)[0]
    card.present(other)
    sim.run(3 * 4096)
    assert reader.cards()[-1] == other


@pytest.mark.parametrize("tag_div", [3.875, 4.125])
def test_reader_follows_a_card_whose_clock_is_three_percent_off(tag_div):
    sim, card, reader = bench_with_reader(tag_div=tag_div)
    for nibbles in cards(SEED + 6, 3):
        card.present(nibbles)
        assert reader.read(lambda: sim.run(4300)) == nibbles


def test_reader_refuses_what_is_not_a_card():
    nibbles = cards()[0]
    # a wrong parity, a missing stop bit
    for where in (9 + 5 * 6 + 1, 9 + 5 * 3 + 4, 60, 63):
        sim, card, reader = bench_with_reader()
        bits = driver.frame(nibbles)
        bits[where] ^= 1
        card.present_bits(bits)
        sim.run(4 * 4096)
        got = reader.cards()
        assert got and all(g is None for g in got)
        assert reader.read(lambda: sim.run(4096)) is None
    # the level the wrong way up; and put right by the driver's setting
    sim, card, reader = bench_with_reader()
    sim.host.bus.write(0x11, 1 << PIN)                                 # PAD_OUT_INV: the card's pad turned over
    card.present(nibbles)
    assert reader.read(lambda: sim.run(4096)) is None
    sim, card, reader = bench_with_reader(invert=True)
    sim.host.bus.write(0x11, 1 << PIN)
    card.present(nibbles)
    assert reader.read(lambda: sim.run(4096)) == nibbles
    # a reader made wrong on purpose: it looks at the line just after the middle of a bit, not in the next bit
    bad = SOURCE.replace("jmp bit            [18]", "jmp bit            [2]")
    assert bad != SOURCE
    sim, card, reader = bench_with_reader(reader_source=bad)
    card.present(nibbles)
    assert reader.read(lambda: sim.run(4096)) is None


# ---- the PSK version: no judge -------------------------------------------------------
def test_psk_by_the_rule_of_the_data_sheet():
    """With `datarate=16` the decoder reads this waveform as an endless row
    of equal bits and reports no card: it does not decode PSK. So the check
    is the data sheet's own sentences: the switch changes at every period of
    the field, but where a bit of 16 periods begins it changes for a 1 and
    does not for a 0. Here with a tick of one clock: a period is 8 clocks."""
    pin = 3
    b = {}
    sim = b["sim"] = Sim(pads=lambda: b["sim"].out[-1] & b["sim"].oe[-1] if b["sim"].out else 0)
    card = driver.Em4100Tag(sim.host, 3, PROGS["em4100_psk"], pin, CLK, psk=True, div=1)
    for nibbles in cards():
        card.present(nibbles)
        start = len(sim.out)
        sim.run(128 * 64 * 3)
        wave = sim.line(pin)[start:]
        changes = {k for k in range(1, len(wave)) if wave[k] != wave[k - 1]}
        first = min(changes)                              # the first header bit is a 1: it begins with a change
        want = driver.frame(nibbles, psk=True) * 3
        seen = 0
        for k in range(first, len(wave) - 8, 8):
            period = (k - first) // 8
            if period % 16:
                assert k in changes
            else:
                assert (k in changes) == bool(want[period // 16])
                seen += 1
        assert seen >= 180 and all((k - first) % 8 == 0 for k in changes)
        out = decode(wave, CLK, "em4100:data=0:datarate=16:coilfreq=5000000", channels=1)
        assert not any(x.startswith("Tag") for x in out)
    # the PSK memory: odd parity in the first two rows
    bits = driver.frame([0x3, 0x7] + [0] * 8, psk=True)
    assert bits[9:19] == [0, 0, 1, 1, 1, 0, 1, 1, 1, 0]


# ---- the card that takes its time from the field ---------------------------------------
FIELD, FIELD_IN, FPAD = 12, 4, 3                  # the field's pad, the pad it is heard on, the card's pad


def bench_in_a_field(field_div, periods_per_bit=64):
    """Machine 2 makes a field (two ticks a period), a wire takes it to pad
    FIELD_IN, and machine 3 is the card that counts its periods."""
    b = {}

    def pads():
        if not b["sim"].out:
            return 0
        out, oe = b["sim"].out[-1], b["sim"].oe[-1]
        return (out & oe & (1 << FPAD)) | ((out >> FIELD) & 1) << FIELD_IN
    sim = b["sim"] = Sim(pads=pads)
    field = driver.Em4100Field(sim.host, 2, PROGS["em4100_field"], FIELD, CLK, coil_hz=CLK / (2 * field_div))
    card = driver.Em4100FieldTag(sim.host, 3, PROGS["em4100_tag_field"], FPAD, FIELD_IN, periods_per_bit)
    return sim, card


@pytest.mark.parametrize("field_div,periods", [(10, 64), (8.25, 64), (10, 32)])
def test_card_timed_by_the_field(field_div, periods):
    """Quick fields (a period of 16.5 to 25 clocks, where 125 kHz is 320):
    the same card program in each, and the decoder told the field's
    frequency and the periods a bit, as its settings mean them."""
    sim, card = bench_in_a_field(field_div, periods)
    coil = round(CLK / (2 * field_div))
    for nibbles in cards(SEED + 8, 1):
        card.present(nibbles)
        start = len(sim.out)
        sim.run(int(2 * field_div * periods * 64 * 3.2))
        wave = sim.line(FPAD)[start:]
        out = decode(wave, CLK, "em4100:data=0:coilfreq=%d:datarate=%d" % (coil, periods), channels=1)
        assert frames_after_first_tag(out, nibbles) >= 1
        # every half bit is that many periods of the field, give or take the few clocks of the program's
        # own steps. (But the very first of a card, which begins wherever in a period the host's words came.)
        half = 2 * field_div * periods / 2
        assert all(min(abs(n - half), abs(n - 2 * half)) <= 4 for _, n in runs(wave)[2:-1])
        assert manchester(wave, round(half))[:128] == driver.frame(nibbles) * 2


# ---- through the SPI port ----------------------------------------------------------------
def test_through_the_spi_port():
    """The driver's writes as bytes on the chip's SPI port (`Sim(spi=True)`),
    as a real host would send them. After the two words of the card the host
    is silent, so there is nothing for a slow link to be late for."""
    sim = Sim(spi=True)
    card = tag_on(sim, div=40)                            # a tick of 40 clocks: a bit of 640
    nibbles = cards(SEED + 9, 1)[0]
    wave = show(sim, card, nibbles=nibbles, clocks_per_bit=640, frames=3.2)
    out = decode(wave, CLK, "em4100:data=0:coilfreq=4000000", channels=1)
    assert frames_after_first_tag(out, nibbles) >= 1
    assert {n for _, n in runs(wave)[1:-1]} == {320, 640}
