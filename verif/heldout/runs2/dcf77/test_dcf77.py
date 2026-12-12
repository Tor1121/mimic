"""dcf77 (the PTB's time signal on 77.5 kHz, as the level a demodulator
gives), held-out round 2.

    export SIGROKDECODE_DIR=/tmp/sigrok_src/lsd/decoders LD_LIBRARY_PATH=/tmp/sigrok_judge
    cd sw && python3 -m pytest -q ../verif/heldout/runs2/dcf77/test_dcf77.py

The programs of dcf77.pio run on the reference model (mimic.sim.Sim); the
level of the pad goes to sigrok's `dcf77` decoder, and what the decoder
reports is compared with what was sent, for three contents drawn from a
seed.

About the clock, because this protocol is slow. A minute of the signal is
2,400,000,000 clocks of a 40 MHz chip, and the model does some 50,000 a
second. So all tests but one run the model as a chip with a clock of
1,280 Hz and a divider of 2, where the chip at 40 MHz has a divider of
62,500. The tick, 1.5625 ms, is the same, the programs are the same words,
and every time on the wire is the same number of ticks; the decoder is
told 1,280 samples a second. `test_at_40_mhz_...` runs the first second at
the real clock and the real divider and counts the clocks of a mark.

What is tested:
  - the transmitter fed by the host: three minutes from a seed;
  - the transmitter fed by the store, the host silent: three more;
  - the wave against the description, to the tick;
  - the first mark at 40 MHz with the divider 62,500;
  - the second role, the receiver: from the chip's own transmitter, and
    from a signal the test makes from the description;
  - a parity bit that is wrong is called wrong by the decoder and by the
    driver's `parse`;
  - programs made wrong on purpose, which must not be accepted.
"""
import pathlib
import random
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[3]
for p in (ROOT / "sw", ROOT / "sw" / "tests", HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import pytest

import sigrok
from mimic.asm import assemble
from mimic.sim import Sim

import driver
from driver import Dcf77Rx, Dcf77Tx, MESZ, MEZ, frame, parse, symbols, words

pytestmark = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")

DIV = 2                                          # the model's divider in these tests
RATE = driver.TICKS_PER_SECOND * DIV             # ... and its clock: 1,280 Hz. A tick is 1.5625 ms, as at 40 MHz / 62,500
SECOND = RATE                                    # clocks in a second
TX_PIN, RX_PIN = 8, 1
SEED = 0xDCF77
SOURCE = (HERE / "dcf77.pio").read_text()
PROGS = assemble(SOURCE)


def contents(seed=SEED, n=3):
    """Times and dates drawn from the seed, every field over its whole
    range, with the flags and the reserved marks drawn too so that each of
    the 59 marks takes both lengths."""
    rng = random.Random(seed)
    return [dict(minute=rng.randrange(60), hour=rng.randrange(24), day=rng.randint(1, 31),
                 weekday=rng.randint(1, 7), month=rng.randint(1, 12), year=rng.randrange(100),
                 zone=rng.choice([MEZ, MESZ]), zone_change=rng.random() < 0.5,
                 leap_second=rng.random() < 0.5, backup_antenna=rng.random() < 0.5,
                 reserved=rng.getrandbits(14)) for _ in range(n)]


LEAD = symbols(frame(59, 23, 31, 4, 12, 98))[45:]   # the last quarter of some earlier minute: 14 marks and the gap


# ---- the judge ---------------------------------------------------------------
def judge(wave):
    """Everything sigrok's dcf77 decoder reports for the wire."""
    return sigrok.decode(wave, RATE, "dcf77:data=0", channels=1)


def minutes(lines):
    """The decoder's lines, one list for each minute it found. What it
    prints before the first missing mark ("Unknown bit ...") is left out:
    until then it cannot know which mark is which."""
    out = []
    for x in lines:
        if x == "Bit 0: 0" or x == "Bit 0: 1":
            out.append([])
        if out:
            out[-1].append(x)
    return out


def expected(c, bits=None):
    """What the decoder should print for a minute with content `c`: a line
    for each mark and a line for each field. (The decoder calls mark 15 the
    call bit; in the description of 1984 it is the antenna bit.)"""
    bits = frame(**c) if bits is None else bits
    marks = ["Bit %d: %d" % (k, b) for k, b in enumerate(bits)]
    fields = [
        "Start of minute (always 0)",
        "Special bits: " + "".join(str(b) for b in reversed(bits[1:15])),
        "Call bit: " + ("set" if c["backup_antenna"] else "not set"),
        "Summer time announcement: " + ("active" if c["zone_change"] else "not active"),
        "CEST: " + ("in effect" if c["zone"] == MESZ else "not in effect"),
        "CET: " + ("in effect" if c["zone"] == MEZ else "not in effect"),
        "Leap second announcement: " + ("active" if c["leap_second"] else "not active"),
        "Start of encoded time (always 1)",
        "Minutes: %d" % c["minute"], "Minute parity: OK",
        "Hours: %d" % c["hour"], "Hour parity: OK",
        "Day: %d" % c["day"], "Day of week: %d" % c["weekday"], "Month: %d" % c["month"], "Year: %d" % c["year"],
        "Date parity: OK",
    ]
    return marks, fields


def split(minute):
    """A minute of the decoder's lines as (marks, fields), the names of the
    weekday and the month taken off (the description numbers them and
    names neither)."""
    marks = [x for x in minute if x.startswith("Bit ")]
    fields = [re.sub(r"^((?:Day of week|Month): \d+) \(.*\)$", r"\1", x) for x in minute if not x.startswith("Bit ")]
    return marks, fields


def accepted(lines, sent):
    """Did the decoder report exactly the minutes that were sent?"""
    got = [split(m) for m in minutes(lines)]
    return got == [expected(c) for c in sent]


# ---- benches -----------------------------------------------------------------
class Bench:
    """The chip with the transmitter on machine 0 (pad TX_PIN) and, if
    asked, the receiver on machine 1, its pad RX_PIN joined to the
    transmitter's or given by `other(clock)`."""

    def __init__(self, progs=PROGS, per_word=15, rx=False, other=None, tx=True):
        self.other = other
        self.sim = Sim(pads=self._pads)
        self.start = len(self.sim.out)
        self.tx = Dcf77Tx(self.sim.host, 0, progs["dcf77"], TX_PIN, per_word=per_word, clkdiv=DIV) if tx else None
        self.rx = Dcf77Rx(self.sim.host, 1, progs["dcf77_rx"], RX_PIN, clkdiv=DIV) if rx else None
        self.got = []

    def _pads(self):
        sim = getattr(self, "sim", None)
        if self.other is not None:
            return self.other(len(sim.out) if sim is not None else 0) << RX_PIN
        if sim is None or not sim.out:
            return 0
        return ((sim.out[-1] >> TX_PIN) & 1) << RX_PIN

    def run(self, seconds):
        """Let time pass, the host reading the receiver every five seconds."""
        left = int(seconds * SECOND)
        while left > 0:
            n = min(left, 5 * SECOND)
            self.sim.run(n)
            left -= n
            if self.rx is not None:
                self.got += self.rx.poll()

    def wave(self):
        return self.sim.wave(TX_PIN)


def host_fed(sent, progs=PROGS, rx=False, flip=None):
    """The lead and then the minutes, queued by the host as the queue takes
    them. `flip`: marks to turn over in every minute after `frame` made it."""
    b = Bench(progs, rx=rx)
    assert b.tx.send_seconds(LEAD)
    for c in sent:
        bits = frame(**c)
        for k in flip or ():
            bits[k] ^= 1
        while not b.tx.send(bits):
            b.run(5)
    b.run(15 + 60 * len(sent) + 4)               # generous: the queue is empty well before
    assert b.sim.host.tx_empty(0)
    return b


def runs(wave):
    """The wave as [level, clocks] runs."""
    out = []
    for v in wave:
        if out and out[-1][0] == v:
            out[-1][1] += 1
        else:
            out.append([v, 1])
    return out


# ---- the transmitter ---------------------------------------------------------
def test_three_minutes_from_the_host(capsys):
    sent = contents()
    b = host_fed(sent)
    out = judge(b.wave())
    with capsys.disabled():
        print("\nsent:", sent[0])
        print("the decoder's first minute:", minutes(out)[0])
        for m in minutes(out)[1:]:
            print("then:", split(m)[1])
    assert not [x for x in out if "nvalid" in x]
    assert len(minutes(out)) == 3
    assert accepted(out, sent)


def as_described(wave, lead, sent):
    """Is the wave, to the clock, what the description says: a mark at the
    beginning of every second, 0.1 s for a 0 and 0.2 s for a 1, and none in
    the 59th second?"""
    r = runs(wave)
    assert r[0][0] == 0 and r[-1][0] == 0 and len(r) % 2
    pairs = [(r[i][1], r[i + 1][1]) for i in range(1, len(r) - 1, 2)]         # (mark, rest of the second)
    want = []
    for minute in [[b for _, b in lead[:-1]]] + [frame(**c) for c in sent]:
        for k, bit in enumerate(minute):
            high = (SECOND // 5) if bit else (SECOND // 10)
            want.append((high, (2 if k == len(minute) - 1 else 1) * SECOND - high))
    assert len(want) == len(lead) - 1 + 59 * len(sent)
    return pairs[:-1] == want[:-1] and pairs[-1][0] == want[-1][0]             # nothing follows the last mark


def test_three_minutes_from_the_store_with_the_host_silent():
    """The store holds twelve seconds of lead and three minutes as 12-bit
    words, six seconds each, and feeds the queue. After `play_from_store`
    the host does not touch the chip."""
    sent = contents(SEED + 1)
    b = Bench(per_word=6)
    lead = symbols(frame(59, 23, 31, 4, 12, 98))[48:]
    assert b.tx.play_from_store([frame(**c) for c in sent], lead=lead) == 32
    b.sim.run((12 + 180 + 4) * SECOND)
    assert b.sim.host.stream_left()[0] == 0                        # the store has given all it had
    assert as_described(b.wave()[b.start:], lead, sent)
    assert accepted(judge(b.wave()), sent)


def test_the_wave_is_the_descriptions():
    """A mark begins every second on the second, lasts 0.1 s for a 0 and
    0.2 s for a 1, and the 59th second has none: to the clock, so the
    program is right by the description and not only within what a decoder
    lets pass. Two wrong programs the decoder is lenient with or blind to
    are caught here."""
    sent = contents(SEED + 2)
    assert as_described(host_fed(sent).wave(), LEAD, sent)
    for what in ("the first half of a mark cut short", "a second of 0.5 s"):
        assert not as_described(host_fed(sent, progs=wrong(*WRONG_TX[what])).wave(), LEAD, sent)


@pytest.mark.parametrize("bit,clocks", [(0, 4_000_000), (1, 8_000_000)])
def test_at_40_mhz_with_the_real_divider(bit, clocks):
    """The first second at the chip's own clock: divider 62,500, so a mark
    of 0.1 s is 4,000,000 clocks and one of 0.2 s is 8,000,000. (A whole
    second would be forty million clocks of the model, a quarter of an
    hour; the marks are what there is time for. This test takes minutes.)"""
    sim = Sim()
    tx = Dcf77Tx(sim.host, 0, PROGS["dcf77"], TX_PIN)              # clk_hz = 40 MHz, no divider given: 62,500
    assert driver.divider() == 62500.0
    assert sim.bus.read(0x20) == 62500 << 16                       # SM0_CLKDIV: INT = 62,500, FRAC = 0
    assert tx.send_seconds([(1, bit)] + [(0, 0)] * 14)
    model, edges, last = sim.model, [], 0
    for _ in range(clocks + 200_000):
        model.step(0, None, None)
        v = (model.pads_out >> TX_PIN) & 1
        if v != last:
            edges.append(model.cycle)
            last = v
            if len(edges) == 2:
                break
    assert len(edges) == 2 and edges[1] - edges[0] == clocks


# ---- the receiver (the second role) -----------------------------------------
def test_the_receiver_reads_the_chips_own_transmitter():
    sent = contents(SEED + 3)
    b = host_fed(sent, rx=True)
    assert b.got == [frame(**c) for c in sent]
    for bits, c in zip(b.got, sent):
        p = parse(bits)
        assert p["ok"] and all(p[k] == c[k] for k in c)
    assert accepted(judge(b.wave()), sent)                         # and the decoder read the same wire


def spec_wave(seconds, short=0.1, long=0.2):
    """A signal made by the test from the description, not by the chip:
    for each second a mark of `short` or `long` seconds or none."""
    wave = []
    for a, bit in seconds:
        high = 0 if not a else round((long if bit else short) * SECOND)
        wave += [1] * high + [0] * (SECOND - high)
    return wave + [0] * (4 * SECOND)


@pytest.mark.parametrize("short,long", [(0.1, 0.2), (0.08, 0.22), (0.12, 0.18)])
def test_the_receiver_reads_a_signal_made_from_the_description(short, long):
    """The receiver alone. The first pair of lengths is the description's;
    the other two show how far off a mark may be (the description gives no
    tolerance: the program looks 0.15 s after a mark began)."""
    sent = contents(SEED + 4)
    wave = spec_wave(LEAD + [s for c in sent for s in symbols(frame(**c))], short, long)
    b = Bench(rx=True, tx=False, other=lambda clock: wave[clock] if clock < len(wave) else 0)
    b.run(len(wave) / SECOND)
    assert b.got == [frame(**c) for c in sent]
    assert [parse(x)["ok"] for x in b.got] == [True] * 3


def test_the_receiver_drops_a_minute_with_a_mark_missing():
    """A mark lost on the way makes a second gap of 1.8 s: the receiver's
    driver gives neither part of that minute, and reads the next one."""
    sent = contents(SEED + 5)
    secs = LEAD + [s for c in sent for s in symbols(frame(**c))]
    secs[15 + 60 + 20] = (0, 0)                                    # the second minute loses its mark 20
    wave = spec_wave(secs)
    b = Bench(rx=True, tx=False, other=lambda clock: wave[clock] if clock < len(wave) else 0)
    b.run(len(wave) / SECOND)
    assert b.got == [frame(**sent[0]), frame(**sent[2])]


# ---- the judge is not a rubber stamp ----------------------------------------
@pytest.mark.parametrize("mark,says", [(28, "Minute parity: INVALID!"), (35, "Hour parity: INVALID!"),
                                       (58, "Date parity: INVALID!")])
def test_a_wrong_parity_is_seen(mark, says):
    """The right programs, one parity mark turned over: the decoder says
    so, and so does the driver's `parse` of what the receiver read."""
    sent = contents(SEED + 6, 1)
    b = host_fed(sent, rx=True, flip=[mark])
    out = judge(b.wave())
    assert says in out and not accepted(out, sent)
    assert len(b.got) == 1 and not parse(b.got[0])["ok"]


# ---- programs made wrong on purpose -----------------------------------------
def wrong(old, new, program="dcf77"):
    """The programs with one line changed."""
    assert SOURCE.count(old) == 1, old
    progs = assemble(SOURCE.replace(old, new))
    assert progs[program].instructions != PROGS[program].instructions
    return progs


WRONG_TX = {
    "every mark a long one": ("    out pins, 1     [31]    ; 100 ms", "    out null, 1     [31]    ; 100 ms"),
    "a mark that never ends": ("    set pins, 0     [31]    ; 200 ms", "    set pins, 1     [31]    ; 200 ms"),
    "the first half of a mark cut short": ("    nop             [31]    ;  50 ms", "    nop                     ;  50 ms"),
    "a second of 0.5 s": ("    set x, 14       [31]", "    set x, 4        [31]"),
}


@pytest.mark.parametrize("what", sorted(WRONG_TX))
def test_a_wrong_transmitter_is_not_accepted(what):
    sent = contents()
    b = host_fed(sent, progs=wrong(*WRONG_TX[what]))
    out = judge(b.wave())
    print("\n%s -> %d minutes found; %s" % (what, len(minutes(out)), sorted(set(x for x in out if not x.startswith(("Bit ", "Unknown bit"))))))
    assert not accepted(out, sent)


def test_a_wrong_receiver_is_not_accepted():
    """A receiver that looks 0.05 s after a mark began, not 0.15 s, calls
    every mark a 1: no minute it gives is one that was sent."""
    sent = contents(SEED + 3)
    b = host_fed(sent, progs=wrong("    nop             [31]\n    nop             [31]\n    nop             [29]",
                                   "    nop             [29]", "dcf77_rx"), rx=True)
    assert len(b.got) == 3
    assert all(x == [1] * 59 for x in b.got)
    assert not any(parse(x)["ok"] for x in b.got)


def test_a_wrong_driver_is_not_accepted():
    """The right program fed wrongly: digits with the highest weight first."""
    sent = contents()
    b = Bench()
    assert b.tx.send_seconds(LEAD)
    for c in sent:
        bits = frame(**c)
        for a, n in ((21, 7), (29, 6), (36, 6), (42, 3), (45, 5), (50, 8)):
            bits[a:a + n] = bits[a:a + n][::-1]
        while not b.tx.send(bits):
            b.run(5)
    b.run(200)
    assert not accepted(judge(b.wave()), sent)
