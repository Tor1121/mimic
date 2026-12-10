"""XY2-100 on the reference model, judged by sigrok's `xy2-100` decoder.

Run from the `sw` directory of the repository:

    export SIGROKDECODE_DIR=... LD_LIBRARY_PATH=...     # the round's decoders
    python3 -m pytest -q ../verif/heldout/runs/xy2-100/test_xy2-100.py

What is compared with what:

- Controller role. The chip drives CLOCK, SYNC, X, Y and Z. sigrok reads
  the pads and must report, for every line, the positions the test sent,
  in order, every word a "16 bit Position Frame" with parity "OK" and no
  warning. A head written here in Python (not a program for the chip)
  answers on STATUS; sigrok must report its words and so must the chip.
- Three contents drawn from SEED.
- The fastest clock, and the same through the chip's SPI port.
- Head role. A second modelled chip takes the head's place on the first
  one's wires. What it received is compared with what was sent, and sigrok
  reads the STATUS it drives.
- Programs made wrong on purpose are not accepted.
"""
import pathlib
import random
import sys

HERE = pathlib.Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
for p in (SW / "tests", SW, HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import pytest                              # noqa: E402

import driver as D                         # noqa: E402
import sigrok                              # noqa: E402
from mimic.sim import Sim                  # noqa: E402
from sigrok import decode, pack            # noqa: E402

pytestmark = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")

SEED = 20261210
CLK_HZ = 40_000_000                        # the chip's clock; one sample a clock goes to sigrok
SOURCE = D.PIO.read_text()

# the controller's pads
CLK, SYNC, X, Y, Z, STAT = 8, 9, 10, 11, 12, 0
DATA = (X, Y, Z)
FIRST = 0x8000                             # what the driver sends until told otherwise


# ---- helpers -------------------------------------------------------------------
def signed(pos):
    """sigrok prints a position as a signed 16-bit number."""
    return pos - 0x10000 if pos & 0x8000 else pos


def squeeze(seq):
    """Runs of equal values as one: a position is repeated on the wire
    until the next one comes."""
    out = []
    for v in seq:
        if not out or out[-1] != v:
            out.append(v)
    return out


def runs(wave):
    out = []
    for v in wave:
        if out and out[-1][0] == v:
            out[-1][1] += 1
        else:
            out.append([v, 1])
    return out


def judge(clk, sync, data, status=None):
    """sigrok's verdict on one data line (and STATUS): positions, frame
    types, parity results, warnings, status words."""
    waves = [clk, sync, data] + ([status] if status is not None else [])
    spec = "xy2-100:clk=0:sync=1:data=2" + (":status=3" if status is not None else "")
    samples = pack(*waves)

    def ask(classes):
        return decode(samples, CLK_HZ, spec, "xy2-100=" + classes, channels=len(waves))
    found = {"positions": [int(v) for v in ask("position")],
             "types": ask("type"), "parity": ask("parity"), "warnings": ask("warning")}
    if status is not None:
        found["status"] = [int(v.split()[1], 16) for v in ask("status")]
    return found


def clean(found, words=None):
    """Every word a 16-bit position with good parity, nothing to warn of."""
    n = len(found["positions"])
    return (n > 0 and (words is None or n >= words)
            and found["types"] == ["16 bit Position Frame"] * n
            and found["parity"] == ["OK"] * n and found["warnings"] == [])


def own_words(clk, sync, data):
    """This test's own reading of the wire, with no help from sigrok: a
    line is read where CLOCK falls, and the bit read while SYNC is low is
    the last of a word. Returns the words between two such bits, as lists
    of bits."""
    words, cur = [], None
    for i in range(1, len(clk)):
        if clk[i - 1] and not clk[i]:
            if cur is not None:
                cur.append(data[i - 1])            # (the level just before the edge)
            if not sync[i - 1]:
                if cur is not None:
                    words.append(cur)
                cur = []
    return words


def own_positions(clk, sync, data):
    """The positions on a line, or None for a word that is not 20 bits,
    0 0 1 in front and even parity."""
    return [D.word_position(int("".join(map(str, w)), 2)) if len(w) == 20 else None
            for w in own_words(clk, sync, data)]


def wire_right(sim, sent, half=10):
    """What the wire must look like whoever reads it: CLOCK without a gap,
    SYNC low for one clock period in twenty, SYNC and the data lines
    changing only where CLOCK rises, and the words (framed by SYNC, read
    where CLOCK falls) those that were sent."""
    clk, sync = sim.wave(CLK), sim.wave(SYNC)
    if 1 not in sync or 1 not in clk:
        return False
    ok = {n for _, n in runs(clk[clk.index(1):])[:-1]} == {half}
    s = runs(sync[sync.index(1):])[:-1]
    ok &= {n for v, n in s if v} == {38 * half} and {n for v, n in s if not v} == {2 * half}
    for n, pin in enumerate(DATA):
        line = sim.wave(pin)
        ok &= all(clk[i] and not clk[i - 1] for i in range(1, len(clk))
                  if sync[i] != sync[i - 1] or line[i] != line[i - 1])
        got, want = own_positions(clk, sync, line), squeeze([xyz[n] for xyz in sent])
        # (this reading begins at the first word that follows a SYNC low,
        # so the driver's first word may or may not be in it)
        ok &= None not in got and squeeze(got) in (want, squeeze([FIRST] + want))
    return bool(ok)


class PythonHead:
    """A scan head's STATUS output, written here and not for the chip: it
    watches CLOCK and SYNC and puts its word on STATUS, a bit at every
    rising edge of CLOCK, `lag` clocks late. The bit after the one where
    SYNC was low at CLOCK's falling edge is the first of a word. Each word
    of `words` is sent `hold` times; the last one for ever."""

    def __init__(self, words, hold=10, lag=1):
        self.sim = None
        self.words, self.hold, self.lag = list(words), hold, lag
        self.sent = []
        self.clk = self.level = 0
        self.bit = None                   # not in step yet
        self.pipe = [0] * lag

    def pads(self):
        out = self.sim.model.pads_out
        clk, sync = (out >> CLK) & 1, (out >> SYNC) & 1
        if clk and not self.clk and self.bit is not None:
            if self.bit == 0:
                k = min(len(self.sent) // self.hold, len(self.words) - 1)
                self.word = self.words[k]
                self.sent.append(self.word)
            self.level = (self.word >> (19 - self.bit)) & 1
            self.bit = (self.bit + 1) % 20
        if self.clk and not clk and not sync:
            self.bit = 0                  # that was the last bit of a word
        self.clk = clk
        self.pipe.append(self.level)
        return self.pipe.pop(0) << STAT


def controller(bit_hz=2e6, status_words=None, text=None, spi=False, lag=1, hold=10):
    head = PythonHead(status_words or [0], hold=hold, lag=lag)
    sim = Sim(pads=head.pads, spi=spi)
    head.sim = sim
    ctl = D.Controller(sim.host, D.programs(text), pin_clk=CLK, pins_data=DATA,
                       pin_status=STAT, clk_hz=CLK_HZ, bit_hz=bit_hz, first=FIRST)
    return sim, ctl, head


def given(sim, pin):
    return [(v >> pin) & 1 for v in sim.inp]


def content(rng, n=6):
    """One content: n positions for each of X, Y and Z, and three status
    words in the shape of a position word (0 0 1, sixteen bits, parity)."""
    pos = [[rng.randrange(0x10000) for _ in DATA] for _ in range(n)]
    stat = [D.position_word(rng.randrange(0x10000)) for _ in range(3)]
    return pos, stat


def run_controller(pos, stat, bit_hz=2e6, text=None):
    """Send a content from the controller. Returns the bench, what the
    chip's own STATUS machine collected, and the head model."""
    word_clocks = round(20 * CLK_HZ / bit_hz)
    hold = 2 * len(pos) // len(stat) + 1
    sim, ctl, head = controller(bit_hz, stat, text, hold=hold)
    got = []
    for xyz in pos:
        ctl.send(*xyz)
        sim.run(2 * word_clocks - 7)       # (not a multiple of a word: the writes drift against the words)
        got += ctl.read_status()
    for _ in range(6):                     # the last positions leave, and the last status word comes
        sim.run(2 * word_clocks)
        got += ctl.read_status()
    return sim, got, head


# ---- the controller: three contents from a seed -------------------------------------
@pytest.mark.parametrize("k", range(3))
def test_controller(k):
    rng = random.Random(SEED)
    for _ in range(k + 1):
        pos, stat = content(rng)
    sim, got_status, head = run_controller(pos, stat)
    clk, sync, status = sim.wave(CLK), sim.wave(SYNC), given(sim, STAT)

    # the wire, by this test's own eyes (sigrok does not look at all of it:
    # see test_what_the_judge_does_not_see)
    assert wire_right(sim, pos)

    # sigrok, line by line
    for n, pin in enumerate(DATA):
        found = judge(clk, sync, sim.wave(pin), status)
        assert clean(found, words=2 * len(pos)), found
        sent = [signed(p) for p in [FIRST] + [xyz[n] for xyz in pos]]
        assert squeeze(found["positions"]) == squeeze(sent)
    # STATUS: sigrok prints the first 19 of the 20 bits. It saw the head's
    # words, and so did the chip (which keeps all 20)
    told = squeeze(head.sent)
    assert told == stat
    assert squeeze(found["status"]) == [w >> 1 for w in told]
    assert squeeze(got_status) == [0] + told                    # (0: the first word, before the head was in step)
    assert len(got_status) >= len(found["status"]) - 2          # and none was dropped on the way


def test_every_position_is_one_word_when_the_host_keeps_up():
    """Eight positions written at once (the TX FIFO holds eight): each is
    on the wire for exactly one word, 100,000 positions a second at 2 MHz."""
    rng = random.Random(SEED + 1)
    pos = [rng.randrange(0x10000) for _ in range(8)]
    sim, ctl, _ = controller()
    sim.run(900)
    for p in pos:
        sim.host.put(0, D.tx_word(D.position_word(p)))          # (the model's bus: a write is one clock)
    sim.run(12 * 400)
    found = judge(sim.wave(CLK), sim.wave(SYNC), sim.wave(X))
    assert clean(found)
    seen = found["positions"]
    at = seen.index(signed(pos[0]))
    assert seen[at:at + 8] == [signed(p) for p in pos]
    assert set(seen[at + 8:]) == {signed(pos[-1])}             # then the last one, again and again


# ---- how fast -----------------------------------------------------------------------
@pytest.mark.parametrize("bit_hz", [20e6, 10e6, 5e6, 4e6, 2e6, 1e6])
def test_controller_rates(bit_hz):
    """The data lines at every whole divider's rate up to the top: divider
    1, CLOCK = 20 MHz from a 40 MHz chip clock, two samples a bit."""
    pos, stat = content(random.Random(SEED + int(bit_hz)))
    sim, _, _ = run_controller(pos, stat, bit_hz)
    assert wire_right(sim, pos, half=round(CLK_HZ / bit_hz / 2))
    clk, sync = sim.wave(CLK), sim.wave(SYNC)
    for n, pin in enumerate(DATA):
        found = judge(clk, sync, sim.wave(pin))
        assert clean(found, words=2 * len(pos)), found
        assert squeeze(found["positions"]) == squeeze([signed(p) for p in [FIRST] + [xyz[n] for xyz in pos]])


@pytest.mark.parametrize("bit_hz,lag,ok", [(2e6, 1, True), (2e6, 6, True), (5e6, 1, True), (10e6, 0, False)])
def test_status_rates(bit_hz, lag, ok):
    """Reading STATUS has a limit below the data's: the pad's level takes
    two clocks to reach a machine, and the machine reads on the tick where
    CLOCK falls. At 10 MHz that tick is two clocks after the rising edge,
    so even a head with no delay at all (`lag` 0) is read one bit late."""
    pos, stat = content(random.Random(SEED + 7))
    word_clocks = round(20 * CLK_HZ / bit_hz)
    sim, ctl, head = controller(bit_hz, stat, lag=lag, hold=4)
    got = []
    for _ in range(8):
        sim.run(2 * word_clocks)
        got += ctl.read_status()
    assert (squeeze(got)[-3:] == stat) == ok


@pytest.mark.parametrize("together", [False, True, "wrong"])
def test_through_the_spi_port(together):
    """The same driver with the chip's SPI port between host and chip (SPI
    clock = chip clock / 8, the fastest allowed). The wire is the same; the
    host is what limits how often a position can change: an X and a Y take
    672 clocks to write and a word is 400 long.

    With xy2_100_tx on both lines, a word often begins between the two
    writes and the head gets the new X with the old Y. With the `together`
    programs it never does (and with a follower made wrong on purpose, one
    that does not wait for the leader, it does again)."""
    rng = random.Random(SEED + 2)
    pos = [[rng.randrange(0x10000) for _ in range(2)] for _ in range(12)]
    head = PythonHead([0])
    sim = Sim(pads=head.pads, spi=True)
    head.sim = sim
    text = None
    if together == "wrong":                 # a follower that does not wait for the leader's flag
        text = SOURCE.replace("jmp pin ftake ", "jmp ftake     ")
        assert text != SOURCE
    ctl = D.Controller(sim.host, D.programs(text), pin_clk=CLK, pins_data=(X, Y), clk_hz=CLK_HZ, together=bool(together))
    start = len(sim.out)
    for x, y in pos:
        sim.host.put(0, D.tx_word(D.position_word(x)))          # no look at the FIFO level first:
        sim.host.put(1, D.tx_word(D.position_word(y)))          # the machines take words faster than these come
    took = len(sim.out) - start
    sim.run(2000)
    clk, sync = sim.wave(CLK), sim.wave(SYNC)
    assert {n for _, n in runs(clk[clk.index(1):])[:-1]} == {10}                 # CLOCK never stopped
    fx, fy = judge(clk, sync, sim.wave(X)), judge(clk, sync, sim.wave(Y))
    assert clean(fx) and clean(fy)
    assert squeeze(fx["positions"]) == squeeze([signed(FIRST)] + [signed(x) for x, _ in pos])
    assert squeeze(fy["positions"]) == squeeze([signed(FIRST)] + [signed(y) for _, y in pos])
    per_pair = took / len(pos)
    assert 600 < per_pair < 700                                 # 672 clocks: 59,500 X-Y pairs a second
    pairs = squeeze(list(zip(fx["positions"], fy["positions"])))                 # word by word, as the head gets them
    want = [(signed(FIRST), signed(FIRST))] + [(signed(x), signed(y)) for x, y in pos]
    torn = [p for p in pairs if p not in want]
    print("together=%s: clocks per X-Y pair over SPI: %.0f; words with a new X and the old Y: %d of %d"
          % (together, per_pair, len(torn), len(pairs)))
    if together is True:
        assert pairs == want
    else:
        assert torn                                             # (the reason the `together` programs exist)


@pytest.mark.parametrize("bit_hz", [20e6, 10e6, 2e6])
def test_together(bit_hz):
    """Three lines with the `together` programs, the host's writes falling
    anywhere in a word: the wire is right, sigrok reads every line, and no
    word carries the new position on one line and the old on another."""
    rng = random.Random(SEED + 5)
    pos = [[rng.randrange(0x10000) for _ in DATA] for _ in range(20)]
    word_clocks = round(20 * CLK_HZ / bit_hz)
    sim = Sim()
    ctl = D.Controller(sim.host, D.programs(), pin_clk=CLK, pins_data=DATA, clk_hz=CLK_HZ, bit_hz=bit_hz,
                       first=FIRST, together=True)
    for xyz in pos:
        for sm, p in enumerate(xyz):
            sim.host.put(sm, D.tx_word(D.position_word(p)))
            sim.run(rng.randrange(word_clocks))                 # a gap of up to a word between two lines
        sim.run(word_clocks)
    sim.run(4 * word_clocks)
    clk, sync = sim.wave(CLK), sim.wave(SYNC)
    assert {n for _, n in runs(clk[clk.index(1):])[:-1]} == {word_clocks // 40}
    found = [judge(clk, sync, sim.wave(pin)) for pin in DATA]
    assert all(clean(f) for f in found)
    triples = squeeze(list(zip(*[f["positions"] for f in found])))
    assert triples == [(signed(FIRST),) * 3] + [tuple(signed(p) for p in xyz) for xyz in pos]
    own = squeeze(list(zip(*[own_positions(clk, sync, sim.wave(pin)) for pin in DATA])))
    assert own[-len(pos):] == [tuple(xyz) for xyz in pos]


# ---- the other role: the chip as the scan head ----------------------------------------
B_SYNC, B_CLK, B_X, B_Y, B_Z, B_STAT = 0, 1, 2, 3, 4, 13


class TwoChips:
    """Chip A is the controller, chip B the head, on the same five wires
    and one back. B's clocks are counted by A's: `ratio` B clocks for each
    of A's, so with A's CLOCK made slower B is the faster chip."""

    def __init__(self, bit_hz=2e6, head_text=None):
        self.a_out = 0
        self.wires = {n: [] for n in ("clk", "sync", "x", "y", "z", "status")}
        self.b = Sim(pads=self._b_pads)
        self.a = Sim(pads=self._a_pads)
        self.head = D.Head(self.b.host, D.programs(head_text), pin_sync=B_SYNC,
                           pins_data=(B_X, B_Y, B_Z), pin_status=B_STAT)
        self.ctl = D.Controller(self.a.host, D.programs(), pin_clk=CLK, pins_data=DATA,
                                pin_status=STAT, clk_hz=CLK_HZ, bit_hz=bit_hz, first=FIRST)

    def _b_pads(self):
        o = self.a_out
        return sum(((o >> a) & 1) << b for a, b in ((SYNC, B_SYNC), (CLK, B_CLK), (X, B_X), (Y, B_Y), (Z, B_Z)))

    def _a_pads(self):
        self.a_out = o = self.a.model.pads_out
        self.b.run(1)
        stat = (self.b.model.pads_out >> B_STAT) & 1
        for n, v in zip(("clk", "sync", "x", "y", "z"), (CLK, SYNC, X, Y, Z)):
            self.wires[n].append((o >> v) & 1)
        self.wires["status"].append(stat)
        return stat << STAT


def run_two_chips(pos, stat, bit_hz=2e6, head_text=None):
    word_clocks = round(20 * CLK_HZ / bit_hz)
    t = TwoChips(bit_hz, head_text)
    words = [[], [], []]
    ctl_status = []

    def collect():
        for sm in range(3):
            words[sm] += t.head.words(sm)
        ctl_status.extend(t.ctl.read_status())
    t.a.run(3 * word_clocks)
    for k, xyz in enumerate(pos):
        if k % 2 == 0 and k // 2 < len(stat):
            t.head.set_status(stat[k // 2])
        t.ctl.send(*xyz)
        t.a.run(2 * word_clocks - 7)
        collect()
    for _ in range(4):
        t.a.run(2 * word_clocks)
        collect()
    return t, words, ctl_status


@pytest.mark.parametrize("k", range(3))
@pytest.mark.parametrize("bit_hz,second_chip_reads_status", [(2e6, True), (4e6, False)])
def test_head(bit_hz, second_chip_reads_status, k):
    """The chip in the head's place, for three contents: it receives what
    the controller sent on all three lines, and sigrok reads its STATUS.
    At 4 MHz the head still does both, but its STATUS comes four chip
    clocks after CLOCK's rising edge, and a Mimic on the controller's side
    needs two more to see it: that pair works to 2.5 MHz."""
    rng = random.Random(SEED + 3)
    for _ in range(k + 1):
        pos, stat = content(rng)
    t, words, ctl_status = run_two_chips(pos, stat, bit_hz)
    w = t.wires
    for n, name in enumerate("xyz"):
        sent = [FIRST] + [xyz[n] for xyz in pos]
        got = [D.word_position(v) for v in words[n]]
        assert None not in got                              # header and parity right in every word
        assert squeeze(got) == squeeze(sent)
        found = judge(w["clk"], w["sync"], w[name], w["status"])
        assert clean(found)
        assert len(got) >= len(found["positions"]) - 2      # every word on the wire was received
        assert squeeze(found["positions"]) == squeeze([signed(p) for p in sent])
    assert squeeze(found["status"]) == [0] + [s >> 1 for s in stat]
    assert (squeeze(ctl_status) == [0] + stat) == second_chip_reads_status


def test_head_limits():
    """Where the head role ends, with CLOCK from a second chip on the same
    40 MHz: it receives up to 6.67 MHz (six chip clocks a period; at four,
    the program, four instructions a bit behind a two-clock synchroniser,
    no longer keeps up), and its STATUS is on the wire before CLOCK falls
    up to 4 MHz."""
    pos, stat = content(random.Random(SEED + 4))
    sent = squeeze([FIRST] + [xyz[0] for xyz in pos])
    for bit_hz, receives, status in ((40e6 / 6, True, False), (10e6, False, False)):
        t, words, _ = run_two_chips(pos, stat, bit_hz)
        assert (squeeze([D.word_position(v) for v in words[0]]) == sent) == receives
        found = judge(t.wires["clk"], t.wires["sync"], t.wires["x"], t.wires["status"])
        assert (squeeze(found["status"]) == [0] + [s >> 1 for s in stat]) == status


# ---- programs made wrong on purpose ------------------------------------------------------
def change(old, new, count=1):
    assert SOURCE.count(old) >= count, old
    return SOURCE.replace(old, new, count)


def sides(swap):
    """The transmitter with its side-set values exchanged (CLOCK is bit 0,
    SYNC bit 1)."""
    a, b = SOURCE.index(".program xy2_100_tx"), SOURCE.index(".program xy2_100_status")
    tx = SOURCE[a:b]
    for old, new in swap.items():
        assert "side %d" % old in tx
        tx = tx.replace("side %d" % old, "side #%d" % new)
    return SOURCE[:a] + tx.replace("#", "") + SOURCE[b:]


# wrong, and sigrok says so
WRONG = {
    "a word of 19 bits": change("set y, 16 ", "set y, 15 "),
    "the second bit not taken from the word": change("out pins, 2 ", "out pins, 1 "),
    "the first bit forgotten": change("mov pins, osr       side 3", "nop                 side 3"),
    "SYNC upside down": sides({3: 1, 2: 0, 1: 3, 0: 2}),
    "SYNC never low": sides({1: 3, 0: 2}),
    "SYNC low in the first bit, not the last": change("mov pins, osr       side 3", "mov pins, osr       side 1")
    .replace("mov x, osr          side 2", "mov x, osr          side 0")
    .replace("out pins, 1         side 1      ; bit 20", "out pins, 1         side 3      ; bit 20")
    .replace("pull noblock        side 0", "pull noblock        side 2"),
}
# wrong by this test's reading of the protocol, and sigrok does not notice
UNSEEN = {
    "SYNC falls half a bit late": change("out pins, 1         side 1", "out pins, 1         side 3"),
    "CLOCK upside down": sides({3: 2, 2: 3, 1: 0, 0: 1}),
}


def accepted_by_sigrok(sim, pos):
    clk, sync = sim.wave(CLK), sim.wave(SYNC)
    good = True
    for n, pin in enumerate(DATA):
        found = judge(clk, sync, sim.wave(pin))
        sent = squeeze([signed(p) for p in [FIRST] + [xyz[n] for xyz in pos]])
        good &= clean(found) and squeeze(found["positions"]) == sent
    return good


@pytest.mark.parametrize("what", sorted(WRONG))
def test_wrong_controller_is_not_accepted(what):
    """The same check as test_controller, on a transmitter with one thing
    changed: sigrok does not report the positions that were sent as clean
    16-bit position words. Nor does this test's own reading of the wire."""
    pos, stat = content(random.Random(SEED))
    sim, _, _ = run_controller(pos, stat, text=WRONG[what])
    assert not accepted_by_sigrok(sim, pos), what
    assert not wire_right(sim, pos), what


@pytest.mark.parametrize("what", sorted(UNSEEN))
def test_what_the_judge_does_not_see(what):
    """Two wrong transmitters that sigrok's decoder accepts. Both come to
    the same thing: the decoder looks at the lines where CLOCK falls, and a
    recording in which a line changes in the very sample of that edge
    cannot show that it changed too late (SYNC low for the second half of
    bit 20 only) or on the wrong edge (CLOCK inverted, so that the data
    change where it falls). The test's own reading of the wire rejects
    both; that reading is the author's and not sigrok's, which is why they
    are listed apart."""
    pos, stat = content(random.Random(SEED))
    sim, _, _ = run_controller(pos, stat, text=UNSEEN[what])
    assert not wire_right(sim, pos), what
    assert accepted_by_sigrok(sim, pos), what               # (a record of the judge's limit, not a wish)


def test_the_unchanged_program_is_accepted_by_the_same_check():
    """(So that the test above cannot pass by being unable to accept anything.)"""
    pos, stat = content(random.Random(SEED))
    sim, _, _ = run_controller(pos, stat, text=SOURCE)
    assert accepted_by_sigrok(sim, pos) and wire_right(sim, pos)


WRONG_HEAD = {
    "the head reads every second bit": change("wait 0 jmppin + 1                 ; falling edge: the lines are valid\n    in pins, 1",
                                              "wait 0 jmppin + 1\n    wait 1 jmppin + 1\n    wait 0 jmppin + 1\n    in pins, 1"),
    "the head's STATUS a bit late": change("set y, 19\nsbit:\n    wait 1 jmppin + 1                 ; CLOCK rises:\n    out pins, 1",
                                           "set y, 19\nsbit:\n    wait 1 jmppin + 1\n    wait 0 jmppin + 1\n    wait 1 jmppin + 1\n    out pins, 1"),
}


@pytest.mark.parametrize("what", sorted(WRONG_HEAD))
def test_wrong_head_is_not_accepted(what):
    pos, stat = content(random.Random(SEED + 3))
    t, words, _ = run_two_chips(pos, stat, head_text=WRONG_HEAD[what])
    got = squeeze([D.word_position(v) for v in words[0]])
    found = judge(t.wires["clk"], t.wires["sync"], t.wires["x"], t.wires["status"])
    received = got == squeeze([FIRST] + [xyz[0] for xyz in pos])
    status_read = squeeze(found["status"]) == [0] + [s >> 1 for s in stat]
    assert not (received and status_read), what


def test_the_unchanged_head_is_accepted_by_the_same_check():
    pos, stat = content(random.Random(SEED + 3))
    t, words, _ = run_two_chips(pos, stat, head_text=SOURCE)
    assert squeeze([D.word_position(v) for v in words[0]]) == squeeze([FIRST] + [xyz[0] for xyz in pos])
    found = judge(t.wires["clk"], t.wires["sync"], t.wires["x"], t.wires["status"])
    assert squeeze(found["status"]) == [0] + [s >> 1 for s in stat]
