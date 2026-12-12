"""t55xx.pio on the reference model, read by sigrok's `t55xx` decoder.

    cd sw && python3 -m pytest -q ../verif/heldout/runs2/t55xx/test_t55xx.py

The decoder wants the reader's field itself on its one channel: a square
wave of the coil's frequency that stops in the gaps. It counts the field
clocks between two gaps. So the pad that is judged is the carrier's
(machine 1, t55xx_carrier), which is gated by the envelope that machine 0
(t55xx) makes from the command.

What is compared: for every kind of command of the data sheet, three
contents drawn from a seed; the bits the decoder reports against the bits
sent, and its fields (opcode, password, lock bit, data, address) against
the content. Then: the times on the pads against the data sheet's tables
without the judge (all four downlink protocols, both downlink modes);
programs made wrong on purpose, which must not be accepted; the chip's
40 MHz clock; the fastest the chip can go; and the other role, the chip
as the tag that hears the commands.

Most tests run the model at a chip clock of 1 MHz for a 125 kHz coil
(four clocks to a field clock) to keep them short: every time on the
pads is a number of ticks, and a faster clock changes the dividers and
nothing else. test_chip_clock_40mhz runs the real ratio (320 clocks to a
field clock), through the SPI port.
"""
import os
import pathlib
import random
import sys

HERE = pathlib.Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(SW), str(SW / "tests"), str(HERE)]
if os.path.isdir("/tmp/sigrok_src/lsd/decoders"):          # the round's judge
    os.environ.setdefault("SIGROKDECODE_DIR", "/tmp/sigrok_src/lsd/decoders")
    os.environ.setdefault("LD_LIBRARY_PATH", "/tmp/sigrok_judge")

import pytest

import sigrok
from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode

import driver

needs_sigrok = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")

SOURCE = (HERE / "t55xx.pio").read_text()
PROGS = assemble(SOURCE)
CLK, COIL = 500_000, 125_000
ENV, CARRIER = 2, 9             # the envelope: a bidirectional pad (the carrier's machine reads it back); the field: an output pad
FIELD_IN, TAG_ENV = 10, 3       # the other role: the field comes in on an input pad; the tag's envelope pad
SEED = 20261211

# The decoder's own limits for a gap are 20 field clocks, start gap and
# write gap alike; the data sheet's are 8 (tables 5-9 and 5-10: start gap
# 8 to 50, typically 15; write gap 8 to 20, typically 10). The judge is
# given the data sheet's. test_decoder_as_it_comes runs it untouched on
# gaps of 30 and 20, which the data sheet allows as well. Its guess at an
# EM4100 number inside the data that is written is switched off.
SPEC_GAPS = ":start_gap=8:w_gap=8"
OPTIONS = "t55xx" + SPEC_GAPS + ":em4100_decode=off"
FAST = ":w_zero_min=8:w_zero_max=16:w_one_min=24:w_one_max=32"      # table 5-10, fast downlink

KINDS = ["write", "protected_write", "read", "protected_read", "wake_up", "regular_read", "reset"]


def contents(kind, n=3):
    """n different contents of a command, from the seed."""
    rng = random.Random("%d %s" % (SEED, kind))
    out = []
    while len(out) < n:
        c = dict(page=rng.getrandbits(1), block=rng.getrandbits(3), data=rng.getrandbits(32), lock=rng.getrandbits(1),
                 password=rng.getrandbits(32))
        keep = {"write": ("page", "block", "data", "lock"), "protected_write": ("page", "block", "data", "lock", "password"),
                "read": ("page", "block"), "protected_read": ("page", "block", "password"), "wake_up": ("page", "password"),
                "regular_read": ("page",), "reset": ()}[kind]
        c = {k: c[k] for k in keep}
        if c not in out or kind == "reset" or (kind == "regular_read" and len(out) >= 2):
            out.append(c)
    return out


def issue(rd, kind, c):
    """Send one command; return its bits as the driver made them."""
    return getattr(rd, kind.replace("protected_", ""))(**c)


def wires(sim):
    """The wiring around the chip: the two envelope pads are read back as
    driven, and the field's pad is wired to an input pad."""
    def pads():
        if not sim.out:
            return 0
        o, e = sim.out[-1], sim.oe[-1]
        return (o & e & (1 << ENV | 1 << TAG_ENV)) | ((o >> CARRIER) & 1) << FIELD_IN
    return pads


def bench(progs=PROGS, clk=CLK, coil=COIL, spi=False, **kw):
    sim = Sim(spi=spi)
    sim._pads = wires(sim)
    rd = driver.T55xxReader(sim.host, 0, progs, ENV, clk, coil_hz=coil, carrier_sm=1, carrier_pin=CARRIER, **kw)
    return sim, rd


def transmit(commands, progs=PROGS, clk=CLK, coil=COIL, spi=False, tail_tc=200, **kw):
    """Send (kind, content) one after another. Returns the bits of each as
    sent, the field's pad and the envelope's pad, a sample a clock."""
    sim, rd = bench(progs, clk, coil, spi, **kw)
    sent = []
    for kind, c in commands:
        sent.append(issue(rd, kind, c))
        sim.run(int(4 * clk / coil))
        rd.wait_idle()
    sim.run(int(tail_tc * clk / coil))
    return sent, sim.line(CARRIER), sim.line(ENV)


def judged(wave, clk=CLK, options=OPTIONS, repeat=1):
    """What sigrok's t55xx makes of the field: for every start gap that
    was followed by bits, (the bits, the fields)."""
    lines = decode(wave, int(clk), options, channels=1, idle=0, lead=50, repeat=repeat)
    out = []
    for x in lines:
        if x == "Start gap":
            out.append(([], [], []))
        elif x in ("0", "1"):
            out[-1][0].append(int(x))
        elif x not in ("Write gap", "Bit"):
            out[-1][1 if x == "Write mode exit" else 2].append(x)
    assert all(ends == ["Write mode exit"] for _, ends, _ in out), lines
    for _, _, f in out:                                     # the decoder prints a password without its leading zeros
        f[:] = [x.split(": ")[0] + ": %08X" % int(x.split(": ")[1], 16) if x.startswith(("Password: ", "Data: ")) else x
                for x in f]
    # the first "start gap" is the time before the reader switched its field on: no bits follow it
    return [(bits, fields) for bits, _, fields in out if bits]


def fields(kind, c):
    """The decoder's fields for a command. It knows a command by its
    number of bits: 2 (the opcode alone), 38 (a write) and 70 (a write
    with password). The other lengths (direct access: 6 bits; wake-up: 34)
    it reports as bits only. A direct access with password is 38 bits too,
    and only the tag's password mode tells it from a write (table 6-1), so
    the decoder shows it as one: the first password bit as the lock bit,
    the other 31 and the 0 that follows as data."""
    op = "Opcode: 1%d" % c.get("page", 0)
    if kind == "reset":
        return ["Opcode: 00"]
    if kind == "regular_read":
        return [op]
    if kind == "write":
        return [op, "Lock: %d" % c["lock"], "Data: %08X" % c["data"], "Addr: %d" % c["block"]]
    if kind == "protected_write":
        return [op, "Password: %08X" % c["password"], "Lock: %d" % c["lock"], "Data: %08X" % c["data"], "Addr: %d" % c["block"]]
    if kind == "protected_read":
        return [op, "Lock: %d" % (c["password"] >> 31), "Data: %08X" % (c["password"] << 1 & 0xFFFFFFFF), "Addr: %d" % c["block"]]
    return []


def bits_of(kind, c):
    """The bits of a command, written out here a second time from figure
    5-10, apart from the driver."""
    def b(v, n):
        return [int(x) for x in format(v, "0%db" % n)]
    pwd = b(c["password"], 32) if "password" in c else []
    op = [1, c.get("page", 0)]
    return {"reset": lambda: [0, 0], "regular_read": lambda: op, "wake_up": lambda: op + pwd,
            "write": lambda: op + [c["lock"]] + b(c["data"], 32) + b(c["block"], 3),
            "protected_write": lambda: op + pwd + [c["lock"]] + b(c["data"], 32) + b(c["block"], 3),
            "read": lambda: op + [0] + b(c["block"], 3),
            "protected_read": lambda: op + pwd + [0] + b(c["block"], 3)}[kind]()


def more(block, data):
    """What the decoder adds to a write, by the block's number. Block 7:
    the data once more, as the password (which block 7 of page 0 is). Block
    0: the configuration register taken apart, in nine lines. Two of them
    are compared with the data sheet here, the master key (bits 1 to 4;
    the decoder's name for it is the older tags') and the sequence
    terminator (bit 29). Where the other fields lie is in a figure of the
    data sheet that this session's tool did not give the text of, so the
    other seven lines are only counted."""
    if block == 7:
        return lambda extra: extra == ["Password: %08X" % data]
    if block == 0:
        return lambda extra: (len(extra) == 9 and extra[0] == "Safer Key: %d" % (data >> 28)
                              and extra[7] == "ST-sequence terminator: %d" % (data >> 3 & 1))
    return lambda extra: extra == []


def same(item, kind, c):
    """Is this what the decoder should report for the command?"""
    bits, got = item
    want = fields(kind, c)
    if bits != bits_of(kind, c) or got[:len(want)] != want:
        return False
    if kind in ("write", "protected_write"):
        return more(c["block"], c["data"])(got[len(want):])
    if kind == "protected_read":
        return more(c["block"], c["password"] << 1 & 0xFFFFFFFF)(got[len(want):])
    return got[len(want):] == []


def agree(got, commands):
    return len(got) == len(commands) and all(same(g, k, c) for g, (k, c) in zip(got, commands))


def none_right(got, commands):
    return not any(same(g, k, c) for g in got for k, c in commands)


# ---- the test of the brief: three contents from a seed, per kind of command ---------
@needs_sigrok
@pytest.mark.parametrize("kind", KINDS)
def test_three_contents(kind):
    commands = [(kind, c) for c in contents(kind)]
    sent, field, _ = transmit(commands)
    got = judged(field)
    print(kind, [c for _, c in commands], "->", [("".join(map(str, b)), f) for b, f in got])
    assert sent == [bits_of(k, c) for k, c in commands]
    assert agree(got, commands)


@needs_sigrok
def test_all_kinds_one_after_another():
    rng = random.Random(SEED)
    commands = [(k, contents(k)[rng.randrange(3)]) for k in KINDS]
    rng.shuffle(commands)
    _, field, _ = transmit(commands)
    assert agree(judged(field), commands)


@needs_sigrok
def test_decoder_as_it_comes():
    """The decoder with none of its options touched but the EM4100 guess:
    its gaps must be 20 field clocks at least. The data sheet allows a
    write gap of 20 and a start gap of up to 50, so the program is
    assembled with a start gap of 30 and write gaps of 20."""
    progs = assemble(wide_gaps(SOURCE))
    commands = [(k, contents(k)[0]) for k in KINDS]
    _, field, env = transmit(commands, progs)
    assert agree(judged(field, options="t55xx:em4100_decode=off"), commands)
    gaps = sorted({n for v, n in tc_runs(env) if v == 0})
    assert gaps == [20, 30]
    # and it is its limits, not the program, that keep it from reading gaps of 15 and 10 untouched
    _, field, _ = transmit(commands)
    assert judged(field, options="t55xx:em4100_decode=off") == []


def wide_gaps(source):
    for a, b in ((".define SGAP_A 8", ".define SGAP_A 15"), (".define SGAP_B 1", ".define SGAP_B 9"),
                 (".define WGAP_A 5", ".define WGAP_A 15")):
        assert source.count(a) == 2
        source = source.replace(a, b)
    return source


@needs_sigrok
def test_fast_downlink():
    """The fast downlink mode: 12 field clocks for a 0 and 28 for a 1. The
    decoder's limits for the two are set to those of table 5-10."""
    commands = [(k, contents(k)[1]) for k in KINDS]
    _, field, _ = transmit(commands, fast=True)
    assert agree(judged(field, options=OPTIONS + FAST), commands)
    # the normal mode is not read as the fast one, nor the fast as the normal
    assert not agree(judged(field), commands)
    _, field, _ = transmit(commands)
    assert not agree(judged(field, options=OPTIONS + FAST), commands)


@needs_sigrok
@pytest.mark.parametrize("coil,clk", [(100_000, 500_000), (150_000, 500_000), (134_200, 40_000_000 / 64)])
def test_coil_frequencies(coil, clk):
    """The ends of the tag's range, 100 and 150 kHz, and 134.2 kHz; the
    last two with dividers that are not whole numbers."""
    commands = [("write", contents("write")[2]), ("protected_write", contents("protected_write")[2])]
    _, field, _ = transmit(commands, clk=clk, coil=coil)
    assert agree(judged(field, clk, OPTIONS + ":coilfreq=%d" % coil), commands)


@needs_sigrok
def test_chip_clock_40mhz():
    """One write command at the chip's clock, 40 MHz, and 125 kHz: 320
    clocks to a field clock, 160 to the carrier's tick. The host goes
    through the SPI port."""
    commands = [("write", contents("write")[0])]
    _, field, env = transmit(commands, clk=40_000_000, spi=True, tail_tc=100)
    assert agree(judged(field[::40], 1_000_000), commands)         # every 40th sample: 1 us
    runs_ = runs(env)
    assert {n for v, n in runs_[1:] if v == 0} == {15 * 320, 10 * 320}
    assert {n for v, n in runs_[2:-1] if v == 1} == {24 * 320, 56 * 320}


@needs_sigrok
def test_fastest():
    """The carrier's tick one clock and the envelope's two: the dividers
    at their least. For a 40 MHz clock that is a "coil" of 20 MHz, 160
    times what a tag hears, and a command bit every 34 or 66 clocks."""
    commands = [(k, c) for k in KINDS for c in contents(k)]
    _, field, _ = transmit(commands, clk=40_000_000, coil=20_000_000)
    assert agree(judged(field, 40_000_000, OPTIONS + ":coilfreq=20000000"), commands)


# ---- the times on the pads, against the data sheet's tables, without the judge ----------
def runs(wave):
    out = []
    for v in wave:
        if out and out[-1][0] == v:
            out[-1][1] += 1
        else:
            out.append([v, 1])
    return out


def tc_runs(wave, clk=CLK, coil=COIL):
    """Runs in field clocks; they must be whole numbers of them."""
    per = clk // coil
    r = runs(wave)[1:]                                      # less the time before the pad is driven
    assert all(n % per == 0 for _, n in r[1:-1]), r         # (the first run begins while the host sets the machines up)
    return [(v, n // per) for v, n in r]


# Tables 5-10 to 5-13, typical values, in field clocks: what stands
# between the start gap and the last gap for a row of bits.
def table(bits, protocol, fast):
    d0, d1 = (12, 28) if fast else (24, 56)
    if protocol == "fixed":
        return [d1 if b else d0 for b in bits]
    if protocol == "long_reference":                        # dref 160 (144), d0 = dref - 136 (132), d1 = dref - 104 (116)
        dref = 144 if fast else 160
        return [dref] + [dref - ((116 if fast else 104) if b else (132 if fast else 136)) for b in bits]
    dref = d0                                               # 12 to 72 (8 to 68) are allowed
    if protocol == "zero_reference":                        # d0 = dref, d1 = dref + 16 (8)
        return [dref] + [dref + (8 if fast else 16) * b for b in bits]
    if protocol == "one_of_four":                           # dref + 0, 16, 32, 48 (0, 8, 16, 24) for 00, 01, 10, 11
        return [dref] + [dref + (8 if fast else 16) * (2 * a + b) for a, b in zip(bits[0::2], bits[1::2])]


# Table 6-1: the number of bits of each command, by protocol
LENGTHS = {"write": (38, 38), "read": (6, 6), "protected_write": (70, 72), "protected_read": (38, 40),
           "wake_up": (34, 36), "regular_read": (2, 2), "reset": (2, 2)}


@pytest.mark.parametrize("fast", [False, True])
@pytest.mark.parametrize("protocol", driver.PROTOCOLS)
def test_times_of_the_tables(protocol, fast):
    """Every kind of command in each of the four downlink protocols and
    both modes: the envelope is the start gap (15), the intervals of the
    table with write gaps (10) between and after them, and then the field
    for 6 ms at least (the programming time). The field's pad has one
    period of the coil for every field clock of the envelope."""
    commands = [(k, contents(k)[0]) for k in KINDS]
    sent, field, env = transmit(commands, protocol=protocol, fast=fast)
    r = tc_runs(env)
    assert r[0][0] == 1 and r[0][1] * 8 >= 3000             # field for 3 ms before the first start gap
    padded = protocol in ("zero_reference", "one_of_four")
    k = 1
    for (kind, c), bits in zip(commands, sent):
        assert len(bits) == LENGTHS[kind][padded]
        want = bits_of(kind, c)
        if padded and "password" in c:
            want[2:2] = [0, 0]                              # figure 5-11: two padding zeros after the opcode
        assert bits == want
        between = table(bits, protocol, fast)
        assert r[k] == (0, 15)
        for j, d in enumerate(between):
            assert r[k + 1 + 2 * j] == (1, d), (kind, j)
            assert r[k + 2 + 2 * j] == (0, 10), (kind, j)
        k += 1 + 2 * len(between)
        assert r[k][0] == 1 and (r[k][1] * 8 >= 6000 or k == len(r) - 1)     # 8 us a field clock
        k += 1
    assert k == len(r)
    # the field: as many periods as the envelope has field clocks, each half a field clock high
    per = CLK // COIL
    f = runs(field)[:-1]                                    # (the recording may end in the middle of a period)
    highs = [n for v, n in f if v == 1]
    assert set(highs) == {per // 2}
    pulses, n = [], 0
    for v, length in f[1:]:
        if v == 1:
            n += 1
        elif length > per:                                  # a gap
            pulses.append(n)
            n = 0
    assert pulses[1:] == [d for v, d in r[:-1] if v == 1][1:]       # (the first: the carrier's machine is set up after the envelope's)
    assert pulses[0] * 8 >= 3000
    lows = sorted({length for v, length in f[1:-1] if v == 0})
    assert lows == [per // 2, 10 * per + per // 2, 15 * per + per // 2]


# ---- programs made wrong on purpose ----------------------------------------------------
def swap(a, b, count=1):
    def change(source):
        assert source.count(a) == count, (a, source.count(a))
        return source.replace(a, b)
    return change


WRONG = {
    # a 1 lasts 44 field clocks where 48 to 64 are due (and a 0 lasts 20)
    "ones too short": swap(".define STEP 16 ", ".define STEP 12 "),
    # write gaps of 5 field clocks where 8 are the least
    "write gaps too short": swap(".define WGAP_A 5", ".define WGAP_A 0", 2),
    # no gap after the last bit
    "no last gap": swap("    jmp y-- symbol     side 0 [WGAP_A]     ; the write gap\n    nop                side 0 [WGAP_B]",
                        "    jmp y-- symbol     side 0 [WGAP_A]     ; the write gap\n    nop                side 1 [WGAP_B]", 2),
    # one interval fewer than the host asked for
    "an interval too few": swap("    out y, 8           side 1              ; intervals - 1\n",
                                "    out y, 8           side 1              ; intervals - 1\n    jmp y-- fewer      side 1\nfewer:\n", 2),
    # the carrier does not stop in a gap
    "field without gaps": swap("    wait 1 pin 0       side 0              ; the low half; here for as long as a gap lasts",
                               "    nop                side 0"),
    # a start gap of 7 field clocks where 8 are the least
    "start gap too short": swap(".define SGAP_A 8", ".define SGAP_A 0", 2),
}


@needs_sigrok
@pytest.mark.parametrize("what", list(WRONG))
def test_wrong_program_is_not_accepted(what):
    progs = assemble(WRONG[what](SOURCE))
    commands = [("write", c) for c in contents("write")] + [("regular_read", dict(page=1))]
    _, field, _ = transmit(commands, progs)
    got = judged(field)
    print(what, "->", [("".join(map(str, b)), f) for b, f in got][:4])
    assert not agree(got, commands)
    assert none_right(got, commands)                                    # not one of the commands either
    _, field, _ = transmit(commands)
    assert agree(judged(field), commands)                               # and the program as written is


SLOW_FIELD = swap("    nop                side 1              ; the high half", "    nop                side 1 [2]")


@needs_sigrok
def test_the_judge_does_not_count_field_clocks():
    """A weakness of the judge, kept on record. The data sheet's times are
    numbers of field clocks, and a tag counts them. The decoder measures
    the time between two gaps and divides by the period of the coil it was
    told. So a field at half the coil's frequency (the carrier's high half
    three ticks long: 12 periods where 24 are due) is wrong by the data
    sheet and read by the decoder all the same. That the program as
    written makes one period for every field clock is checked by
    test_times_of_the_tables alone."""
    commands = [("write", c) for c in contents("write")]
    _, field, env = transmit(commands, assemble(SLOW_FIELD(SOURCE)))
    assert agree(judged(field), commands)
    per = CLK // COIL
    pulses, n = [], 0
    for v, length in runs(field)[1:]:
        if v == 1:
            n += 1
        elif length > per:
            pulses.append(n)
            n = 0
    assert {n for n in pulses if n < 100} == {12, 28}               # (the others: the rests between the commands)


# ---- the other role: the chip as the tag that hears the reader ---------------------------
def reader(commands, per, sgap=15, wgap=10, d0=24, d1=56, lead=600, rest=900):
    """A reader written from table 5-10, apart from the chip's: the field
    as a square wave, `per` samples to a field clock, low in the gaps."""
    wave = []

    def on(n):
        wave.extend(([1] * (per // 2) + [0] * (per - per // 2)) * n)
    on(lead)
    for bits in commands:
        wave.extend([0] * (sgap * per))
        for b in bits:
            on(d1 if b else d0)
            wave.extend([0] * (wgap * per))
        on(rest)
    return wave


CORNERS = [dict(), dict(sgap=8, wgap=8, d0=16, d1=48), dict(sgap=50, wgap=20, d0=32, d1=64),
           dict(sgap=8, wgap=20, d0=16, d1=64), dict(sgap=50, wgap=8, d0=32, d1=48)]


@pytest.mark.parametrize("times", CORNERS)
def test_tag_hears_a_reader(times):
    """t55xx_gapdet and t55xx_rx behind a reader that keeps the typical
    times of table 5-10 (every kind of command, three contents each), and
    behind readers at the corners of the table (one content each). The
    host asks for what has come after each command."""
    commands = [(k, c) for k in KINDS for c in contents(k, 1 if times else 3)]
    clk = 1_000_000
    per = clk // COIL
    wave = []
    sim = Sim()
    tag = driver.T55xxTag(sim.host, 2, 3, PROGS, FIELD_IN, TAG_ENV, clk)
    at = len(sim.out)
    base = wires(sim)
    sim._pads = lambda: base() | wave[len(sim.out) - at] << FIELD_IN
    got = []
    for kind, c in commands:
        chunk = reader([bits_of(kind, c)], per, lead=100, rest=200, **times)
        wave += chunk
        end = at + len(wave)
        wave += chunk[-per:] * 40                           # (the field stays on while the host reads)
        sim.run(end - len(sim.out))
        got += tag.poll()
    wave += wave[-per:] * 200
    for _ in range(3):                                      # (a poll in the two ticks of the watchdog's turn gives nothing)
        sim.run(10 * per + 3)
        got += tag.poll()
    assert got == [bits_of(k, c) for k, c in commands]
    pwd = {"protected_write", "protected_read", "wake_up"}
    for (kind, c), bits in zip(commands, got):
        assert driver.parse(bits, kind in pwd) == dict(c, kind=kind.replace("protected_", ""))


def test_tag_hears_the_chips_own_reader():
    """All four machines: 0 and 1 are the reader, 2 and 3 the tag, the
    field's pad wired to an input pad."""
    clk = 1_000_000                                         # the gap detector's tick is an eighth of a field clock
    sim, rd = bench(clk=clk)
    tag = driver.T55xxTag(sim.host, 2, 3, PROGS, FIELD_IN, TAG_ENV, clk)
    commands = [(k, c) for k in KINDS for c in contents(k)]
    got = []
    for kind, c in commands:
        issue(rd, kind, c)
        sim.run(100)
        rd.wait_idle()
        got += tag.poll()
    sim.run(13)
    got += tag.poll()
    assert got == [bits_of(k, c) for k, c in commands]
