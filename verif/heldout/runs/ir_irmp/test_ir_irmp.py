"""ir_irmp.pio on the reference model, read by sigrok's `ir_irmp` decoder.

    cd sw && python3 -m pytest -q ../verif/heldout/runs/ir_irmp/test_ir_irmp.py

The pad's waveform from `mimic.sim.Sim` is given to sigrok-cli and what
the decoder reports is compared with what was sent: for each of thirteen
kinds of frame in five families, three contents drawn from a seed. Then
programs made wrong on purpose, which must not be accepted; the LED's
carrier from a second machine; and the other role, the chip as receiver.

The model runs at a chip clock of 200 kHz to keep the test short (every
time on the line is a count of ticks, and a tick is the clock divided, so
a faster clock changes the divider and nothing else). One frame at the
real 40 MHz takes the model minutes: set IR_IRMP_40MHZ=1 (five frames).
"""
import os
import pathlib
import random
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(SW), str(SW / "tests"), str(HERE)]
if os.path.isdir("/tmp/sigrok_src/lsd/decoders"):          # the round's judge (ORGANISER.md, section 2)
    os.environ.setdefault("SIGROKDECODE_DIR", "/tmp/sigrok_src/lsd/decoders")
    os.environ.setdefault("LD_LIBRARY_PATH", "/tmp/sigrok_judge")

import pytest

import sigrok
from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode

import driver

pytestmark = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")

SOURCE = (HERE / "ir_irmp.pio").read_text()
PROGS = assemble(SOURCE)
CLK = 200_000
PIN = 2                 # a bidirectional pad: with a pull-up, as on a receiver module's output
SEED = 20261210

# What the decoder calls each code, how many bits its address and command
# have, and what IRMP's two numbers are in terms of the fields of the
# frame. For most they are the fields themselves (SAMSUNG48: its two
# command bytes, the first sent the low one).
# SIRCS: IRMP keeps the five "address" (device) bits above the seven
# command bits in its command, and its address is for the bits past twelve
# (the article's change notes say both). MATSUSHITA: IRMP's command is the
# first twelve bits of the frame, the six customer bits (0 here) below the
# six command bits; the article does not say so, the decoder showed it.
CODES = {
    "NEC":        ("NEC", 16, 8, lambda a, c: (a, c)),
    "NEC42":      ("NEC42", 13, 8, lambda a, c: (a, c)),
    "SAMSUNG32":  ("SAMSG32", 16, 16, lambda a, c: (a, c)),
    "MATSUSHITA": ("MATSUSH", 12, 6, lambda a, c: (a, c << 6)),
    "SAMSUNG48":  ("SAMSG48", 16, 16, lambda a, c: (a, c)),
    "TECHNICS":   ("TECHNICS", 0, 11, lambda a, c: (a, c)),
    "JVC":        ("JVC", 4, 12, lambda a, c: (a, c)),
    "VINCENT":    ("VINCENT", 16, 8, lambda a, c: (a, c)),
    "SIRCS":      ("SIRCS", 5, 7, lambda a, c: (0, a << 7 | c)),
    "RC5":        ("RC5", 5, 6, lambda a, c: (a, c)),
    "RC5X":       ("RC5", 5, 6, lambda a, c: (a, c | 0x40)),       # sent as RC5 with a command of 7 bits, the top one set
    "SPEAKER":    ("SPEAKER", 0, 10, lambda a, c: (a, c)),
    # RC6: addresses below 0x80 only. IRMP does not report an RC6 frame whose
    # first address bit is 1 (it gives nothing, or other numbers); the same
    # waveforms are read right by sigrok's own RC6 decoder: see
    # test_rc6_top_address_bit.
    "RC6":        ("RC6", 7, 8, lambda a, c: (a, c)),
}
TIMES = {"SIRCS": 3, "SPEAKER": 2}      # how often a remote sends each frame of these codes
LINE = re.compile(r"Protocol: (\S+) \(\d+\), Address 0x([0-9a-f]+), Command: 0x([0-9a-f]+), Flags: (\S+)")


def contents(protocol, n=3):
    """n different (address, command) pairs for a code, from the seed."""
    rng = random.Random("%d %s" % (SEED, protocol))
    _, abits, cbits, _ = CODES[protocol]
    out = []
    while len(out) < n:
        pair = (rng.getrandbits(abits), rng.getrandbits(cbits))
        if protocol == "NEC" and pair[0] == 0x87EE:
            continue                    # the address by which IRMP knows an Apple remote
        if pair not in out:
            out.append(pair)
    return out


def bench(progs=PROGS, clk=CLK, spi=False):
    sim = Sim(spi=spi)
    sim.pads_in = 1 << PIN              # the pull-up
    return sim, driver.IrTx(sim.host, 0, progs, PIN, clk)


def transmit(frames, progs=PROGS, clk=CLK, tail_ms=30, spi=False):
    """Send (protocol, address, command, keywords) one after another and
    return the level of the pad at every clock."""
    sim, tx = bench(progs, clk, spi)
    for protocol, address, command, kw in frames:
        if protocol == "RC5X":
            protocol, command = "RC5", command | 0x40
        tx.send(protocol, address, command, **kw)
        sim.run(100)
        tx.wait_idle()
    sim.run(int(tail_ms * 1e-3 * clk))
    return sim.line(PIN)


def judged(wave, clk=CLK):
    """What sigrok's ir_irmp makes of the line: (name, address, command, flags)."""
    lines = decode(wave, int(clk), "ir_irmp:ir=0", channels=1, idle=1, lead=50)
    found = [LINE.fullmatch(x) for x in lines]
    assert all(found), lines
    return [(m[1], int(m[2], 16), int(m[3], 16), m[4]) for m in found]


def expected(protocol, pairs):
    name, _, _, irmp = CODES[protocol]
    return [(name,) + irmp(a, c) + ("-",) for a, c in pairs]


def runs(wave):
    out = []
    for v in wave:
        if out and out[-1][0] == v:
            out[-1][1] += 1
        else:
            out.append([v, 1])
    return out


# ---- the test of the brief: three contents from a seed, per code ---------------
@pytest.mark.parametrize("protocol", list(CODES))
def test_three_contents(protocol):
    pairs = contents(protocol)
    times = TIMES.get(protocol, 1)
    wave = transmit([(protocol, a, c, dict(times=times)) for a, c in pairs])
    got = judged(wave)
    print(protocol, [(hex(a), hex(c)) for a, c in pairs], "->", got)
    assert got == expected(protocol, pairs)


def test_one_machine_all_families():
    """One machine and one pad, a frame of each family after another: the
    driver loads the family's program while the line rests."""
    order = ["NEC", "RC5", "SIRCS", "RC6", "SPEAKER", "SAMSUNG48", "RC5X", "MATSUSHITA"]
    sent = [(p,) + contents(p, 1)[0] for p in order]
    got = judged(transmit([(p, a, c, dict(times=TIMES.get(p, 1))) for p, a, c in sent]))
    assert got == [expected(p, [(a, c)])[0] for p, a, c in sent]


def test_nec_key_held():
    """NEC's key-repeat frame (9000 us, 2250 us, a stop bit and nothing
    else): the decoder gives the command again, marked as a repetition."""
    (a, c), = contents("NEC", 1)
    wave = transmit([("NEC", a, c, dict(gap_ms=40)), ("NEC", a, c, dict(repeat=True, gap_ms=96)),
                     ("NEC", a, c, dict(repeat=True))])
    assert judged(wave) == [("NEC", a, c, "-"), ("NEC", a, c, "repeat"), ("NEC", a, c, "repeat")]


def test_sircs_twenty_bits():
    """20-bit SIRCS frames (two FIFO words each) are decoded as SIRCS too.
    How IRMP spreads the eight extra bits over its two numbers is not in
    the article, so only the twelve bits it does describe are compared."""
    rng = random.Random(SEED)
    sent = [(rng.getrandbits(5), rng.getrandbits(7), rng.getrandbits(8)) for _ in range(3)]
    got = judged(transmit([("SIRCS", a, c, dict(extra=e, extra_bits=8, times=3)) for a, c, e in sent]))
    print("SIRCS, 20 bits:", sent, "->", got)
    assert [(name, command & 0xFFF, flags) for name, _, command, flags in got] == [("SIRCS", a << 7 | c, "-") for a, c, _ in sent]
    assert len(set(got)) == 3


def test_rc6_top_address_bit():
    """RC6 frames with the first address bit 1, which IRMP does not report
    as sent. The article has no word on it. So that it is known whether
    the waveform or the judge is at odds with the article's RC6 table,
    the same waveform goes to sigrok's separate RC6 decoder, which reads
    address, command and toggle bit as sent."""
    rng = random.Random(SEED + 6)
    sent = [(0x80 | rng.getrandbits(7), rng.getrandbits(8), k & 1) for k in range(3)]
    wave = transmit([("RC6", a, c, dict(toggle=tg)) for a, c, tg in sent])
    irmp = judged(wave)
    print("RC6, address above 0x7f:", sent, "-> ir_irmp:", irmp)
    assert not set(irmp) & {("RC6", a, c, "-") for a, c, _ in sent}
    fields = decode(wave, CLK, "ir_rc6:ir=0", "ir_rc6=fields", channels=1, idle=1, lead=50)
    print("    ir_rc6:", fields)
    frames, toggle = [], None                    # (that decoder prints some of a frame's first fields twice)
    for x in fields:
        if x.startswith("Toggle: "):
            toggle = int(x[8:])
        elif x.startswith("Address: "):
            frames.append([int(x[9:], 16), None, toggle])
        elif x.startswith("Data: "):
            frames[-1][1] = int(x[6:], 16)
    assert [tuple(f) for f in frames] == sent


# ---- the times on the line, against the article's tables, without the judge -----
def us(n, clk=CLK):
    return n * 1e6 / clk


def test_nec_times():
    (a, c), = contents("NEC", 1)
    r = runs(transmit([("NEC", a, c, {})]))
    assert r[0][0] == 1
    lows = [us(n) for v, n in r[1:] if v == 0]
    highs = [us(n) for v, n in r[1:] if v == 1][:-1]
    assert len(lows) == 34 and len(highs) == 33              # start, 32 bits, stop
    assert abs(lows[0] - 9000) < 100 and abs(highs[0] - 4500) < 100
    assert all(abs(t - 560) < 6 for t in lows[1:])
    bits = driver.nec_bits(a, c)
    assert [abs(t - (1690 if b else 560)) < 15 for t, b in zip(highs[1:], bits)] == [True] * 32


def test_sircs_and_rc5_times():
    r = runs(transmit([("SIRCS", 0x01, 0x15, {})]))
    lows = [us(n) for v, n in r[1:] if v == 0]
    highs = [us(n) for v, n in r[1:] if v == 1][:-1]
    bits = driver.sircs_bits(0x01, 0x15)
    assert lows[0] == pytest.approx(2400, abs=10)
    assert [abs(t - (1200 if b else 600)) < 6 for t, b in zip(lows[1:], bits)] == [True] * 12
    assert all(abs(t - 600) < 6 for t in highs)
    # RC5: every level lasts one or two half bits of 889 us, and the frame
    # is 14 bits less the dark first half of the first start bit
    r = runs(transmit([("RC5", 5, 0x35, {})]))[1:-1]
    assert all(min(abs(us(n) - 889), abs(us(n) - 1778)) < 10 for v, n in r)
    assert sum(us(n) for v, n in r) == pytest.approx(27 * 889, abs=20)


def test_rc6_and_speaker_times():
    """RC6: the leader, and the toggle bit twice as long as the others,
    for both values of it. SPEAKER: every bit a quarter and three quarters."""
    for toggle in (0, 1):
        r = [(v, us(n)) for v, n in runs(transmit([("RC6", 0x2A, 0x55, dict(toggle=toggle))]))[1:-1]]
        assert r[0][0] == 0 and abs(r[0][1] - 2666) < 10 and abs(r[1][1] - 889) < 10
        # after the leader: 1, 000, toggle (double), 0010 1010, 0101 0101; the first half of a 1 is a burst (low)
        halves = []
        for k, b in enumerate([1, 0, 0, 0, toggle] + driver.msb_first(0x2A, 8) + driver.msb_first(0x55, 8)):
            halves += [(1 - b, 889 if k == 4 else 444), (b, 889 if k == 4 else 444)]
        want = []
        for level, t in halves[:-1] if halves[-1][0] == 1 else halves:     # a last dark half is part of the rest
            if want and want[-1][0] == level:
                want[-1][1] += t
            else:
                want.append([level, t])
        assert len(r[2:]) == len(want)
        assert all(v == w and abs(t - wt) < 12 for (v, t), (w, wt) in zip(r[2:], want))
    r = [(v, us(n)) for v, n in runs(transmit([("SPEAKER", 0, 0x2A5, {})]))[1:-1]]
    bits = driver.speaker_bits(0, 0x2A5)
    assert len(r) == 2 * len(bits) - 1
    for k, b in enumerate(bits):
        assert abs(r[2 * k][1] - (1250 if b else 440)) < 30
        if k < len(bits) - 1:
            assert abs(r[2 * k + 1][1] - (440 if b else 1250)) < 30


# ---- programs made wrong on purpose ----------------------------------------------
WRONG = {
    # a 1's pause as long as a 0's plus one tick: 840 us where 1690 are due
    "pdist: ones too short": ("NEC", "    jmp more                   [3]", "    jmp more"),
    # no stop bit: the last pause never ends
    "pdist: no stop bit": ("NEC", "    mov x, isr          side 0 [1]", "    mov x, isr          side 1 [1]"),
    # the start pause 5 ticks (1375 us) whatever the host asks
    "pdist: start pause cut": ("SAMSUNG32", "    jmp x-- start_pause  ", "    nop                  "),
    # a 1's burst 900 us where 1200 are due
    "pwidth: ones too short": ("SIRCS", "    nop                        [1]  ; ... 4 for a 1", "    nop"),
    # the second half of a bit at the level of the first: no change in the middle
    "biphase: no second half": ("RC5", "    mov pins, !x               [1]", "    mov pins, x                [1]"),
    # a bit lasts 7 ticks where 8 are due: half bits of 889 and 667 us
    "biphase: short first half": ("RC5", "    mov pins, x                [3]", "    mov pins, x                [2]"),
    # the middle of every bit the wrong way round: a 0 is sent for a 1
    "pdwidth: bits complemented": ("SPEAKER", "    mov pins, !x               [3]  ; four ticks: still", "    mov pins, x                [3]  ; four ticks: still"),
    # the leader's burst 16 ticks (1776 us) where 24 are due
    "rc6: leader short": ("RC6", "    set y, 3            side 0 [7]  ; the leader: 24 ticks of burst ...\n    nop                        [7]\n", "    set y, 3            side 0 [7]  ; the leader: 24 ticks of burst ...\n"),
}


@pytest.mark.parametrize("what", list(WRONG))
def test_wrong_program_is_not_accepted(what):
    protocol, good, bad = WRONG[what]
    assert SOURCE.count(good) == 1
    progs = assemble(SOURCE.replace(good, bad))
    pairs = contents(protocol)
    times = TIMES.get(protocol, 1)
    frames = [(protocol, a, c, dict(times=times)) for a, c in pairs]
    got = judged(transmit(frames, progs))
    print(what, "->", got)
    assert got != expected(protocol, pairs)
    assert not set(got) & set(expected(protocol, pairs))      # not one of the three contents either
    assert judged(transmit(frames)) == expected(protocol, pairs)   # and the program as written is


# ---- with the carrier, as an LED sends it -----------------------------------------
def test_led_with_carrier():
    """A second machine (ir_carrier) drives an LED with 38 kHz pulses while
    the line is low. A receiver module is modelled here in the plainest
    way: its output is low from a pulse of light until a carrier period
    and a half after the last one. The decoder reads that."""
    clk, led = 320_000, 9
    sim = Sim(pads=lambda: (sim.out[-1] if sim.out and (sim.oe[-1] >> PIN) & 1 else 0xFFFF) & (1 << PIN))
    tx = driver.IrTx(sim.host, 0, PROGS, PIN, clk)
    driver.IrCarrier(sim.host, 1, PROGS["ir_carrier"], led, PIN, clk)
    pairs = contents("NEC")
    for a, c in pairs:
        tx.send("NEC", a, c)
        sim.run(100)
        tx.wait_idle()
    sim.run(int(0.03 * clk))
    light = sim.wave(led)
    period = clk / driver.CARRIER_HZ
    module, last = [], -100
    for k, v in enumerate(light):
        if v:
            last = k
        module.append(0 if k - last < 1.5 * period else 1)
    assert judged(module, clk) == expected("NEC", pairs)
    # the light itself: a start burst of about 9000 us * 38 kHz = 342 pulses, bit bursts of about 21
    bursts, n = [], 0
    for v, length in runs(light):
        if v:
            n += 1
        elif length > 2 * period and n:
            bursts.append(n)
            n = 0
    assert len(bursts) == 3 * 34 and set(bursts[0::34]) <= {340, 341, 342} and set(bursts) - set(bursts[0::34]) <= {21, 22}


# ---- the other role: the chip as the receiver ----------------------------------------
def remote(frames, clk, speed=1.0):
    """A remote control written from the article's NEC table, apart from
    the chip's sender: (address, command) frames, None for a key-repeat
    frame. `speed`: its clock against ours."""
    wave = []

    def add(level, t_us):
        wave.extend([level] * round(t_us * 1e-6 * clk / speed))
    add(1, 5000)
    for f in frames:
        add(0, 9000)
        if f is None:
            add(1, 2250)
        else:
            add(1, 4500)
            for b in driver.nec_bits(*f):
                add(0, 560)
                add(1, 1690 if b else 560)
        add(0, 560)
        add(1, 40000)
    return wave


@pytest.mark.parametrize("speed", [1.0, 0.82, 1.2])
def test_receiver(speed):
    """ir_pdist_rx behind a receiver module: three frames from a remote
    whose clock is up to a fifth off either way, a key-repeat frame among them
    (which has no bits: nothing is reported for it)."""
    pairs = contents("NEC")
    clk, pin = 200_000, 11
    wave = remote([pairs[0], None, pairs[1], pairs[2]], clk, speed)
    sim = Sim(pads=lambda: (wave[len(sim.out)] if len(sim.out) < len(wave) else 1) << pin)
    rx = driver.IrPdistRx(sim.host, 2, PROGS["ir_pdist_rx"], pin, clk)
    sim.run(len(wave) - len(sim.out))
    assert [rx.nec(w) for w in rx.poll()] == pairs


def test_receiver_hears_the_sender():
    """Both roles in one chip: machine 2 reads the pad machine 0 drives."""
    sim = Sim(pads=lambda: (sim.out[-1] if sim.out and (sim.oe[-1] >> PIN) & 1 else 0xFFFF) & (1 << PIN))
    tx = driver.IrTx(sim.host, 0, PROGS, PIN, CLK)
    tx._use("ir_pdist", 560, 2)
    rx = driver.IrPdistRx(sim.host, 2, PROGS["ir_pdist_rx"], PIN, CLK)
    sim.run(200)
    pairs = contents("NEC")
    for a, c in pairs:
        tx.send("NEC", a, c)
        sim.run(100)
        tx.wait_idle()
    assert [rx.nec(w) for w in rx.poll()] == pairs
    pairs = contents("SAMSUNG32")                           # 32 bits of the same shape: 16 of address, 16 of command
    for a, c in pairs:
        tx.send("SAMSUNG32", a, c)
        sim.run(100)
        tx.wait_idle()
    assert [(w & 0xFFFF, w >> 16) for w in rx.poll()] == pairs


def test_rc6_toggle_bit_is_not_judged_by_irmp():
    """A weakness of the judge, kept on record: a program that sends RC6's
    toggle bit no longer than the other bits is wrong by the article's
    table, and IRMP reports its frames all the same. (That the program as
    written does make the bit twice as long is checked only by
    test_rc6_and_speaker_times, against the table: sigrok's separate RC6
    decoder reads address and command of the short one too.)"""
    good = "    mov pins, !x               [7]  ; the toggle bit: halves of 8 ticks\n    mov pins, x                [5]\n"
    bad = "    mov pins, !x               [3]  ; the toggle bit: halves of 8 ticks\n    mov pins, x                [1]\n"
    assert SOURCE.count(good) == 1
    pairs = contents("RC6")
    wave = transmit([("RC6", a, c, {}) for a, c in pairs], assemble(SOURCE.replace(good, bad)))
    assert judged(wave) == expected("RC6", pairs)
    fields = decode(wave, CLK, "ir_rc6:ir=0", "ir_rc6=fields", channels=1, idle=1, lead=50)
    print("short toggle bit, ir_rc6:", fields)
    assert [x for x in fields if x.startswith(("Address", "Data"))] == [x for a, c in pairs for x in ("Address: %02X" % a, "Data: %02X" % c)]


# ---- the real clock ----------------------------------------------------------------
@pytest.mark.skipif(not os.environ.get("IR_IRMP_40MHZ"), reason="slow: set IR_IRMP_40MHZ=1")
@pytest.mark.parametrize("protocol,spi", [("NEC", False), ("SIRCS", False), ("RC5", False), ("NEC", True), ("SAMSUNG48", True)])
def test_at_40_mhz(protocol, spi):
    """One frame with the chip's clock at 40 MHz (the divider is 11,200
    for NEC), the pad sampled at every clock and given to the decoder at
    40 MS/s. With `spi`, the host is behind the chip's SPI port at a
    eighth of the clock, so the words of the frame arrive as slowly as
    they would on the real chip."""
    (a, c), = contents(protocol, 1)
    wave = transmit([(protocol, a, c, dict(gap_ms=16))], clk=40_000_000, tail_ms=4, spi=spi)
    got = judged(wave, 40_000_000)
    print("40 MHz%s:" % (", over SPI" if spi else ""), protocol, (hex(a), hex(c)), "->", got)
    assert got == expected(protocol, [(a, c)])
