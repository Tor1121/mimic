"""Atmel PDI (XMEGA AU manual 8331A, chapter 32) from the program in
avr_pdi.pio, read by sigrok's `avr_pdi` decoder.

Run from the repository's `sw` directory:

    export SIGROKDECODE_DIR=/tmp/sigrok_src/lsd/decoders LD_LIBRARY_PATH=/tmp/sigrok_judge
    cd sw && python3 -m pytest -q ../verif/heldout/runs2/avr_pdi/test_avr_pdi.py

The chip is the programmer. What answers it is `pdi_peer.PdiDevice`, a PDI
written here from the manual, so that both directions are on the wire.
Every run is read three times:

- by sigrok's decoder (the judge): does it report the instructions that
  were sent, with their addresses and data, and the answers?
- by the PDI model: did it take every character without a parity or frame
  error, understand the same instructions, and was the pad never driven
  from both sides at different levels?
- by `wire_is_strict`, the manual's timing read strictly: PDI_CLK never
  stops, PDI_DATA changes only where PDI_CLK falls, and 16 cycles with
  PDI_DATA high come first. (The judge alone does not see when the data
  changes: `test_wrong_edge` shows it.)
"""
import pathlib
import random
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(SW), str(SW / "tests"), str(HERE)]

import sigrok                                   # noqa: E402
from mimic.asm import assemble                  # noqa: E402
from mimic.sim import Sim                       # noqa: E402
from sigrok import decode, pack                 # noqa: E402

import driver                                   # noqa: E402
import pdi_peer                                 # noqa: E402
from driver import Pdi                          # noqa: E402

pytestmark = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")

CLK = 40_000_000
DATA, PDI_CLK = 0, 1
JUDGE = "avr_pdi:reset=0:data=1"
SOURCE = (HERE / "avr_pdi.pio").read_text()
MODE = {0: "*(ptr)", 1: "*(ptr++)", 2: "ptr"}
REGISTER = {0: "status", 1: "reset", 2: "ctrl"}


# ---- what is sent -------------------------------------------------------------
def contents(seed, n=30, answers=True, longest=15):
    """Instructions of every kind of figure 32-14, with sizes, addresses and
    data drawn from the seed: (kind, ...) tuples. With `answers` false only
    those the PDI does not answer; `longest`: the longest answer, in
    characters."""
    rng = random.Random(seed)
    kinds = ["LDCS", "STS", "LDS", "REPEAT+ST", "LD", "KEY", "REPEAT+LD", "STCS", "ST", "REPEAT", "LDS", "LD"]
    if not answers:
        kinds = [k for k in kinds if "L" not in k]
    out = []
    for k in range(n):
        kind = kinds[k] if k < len(kinds) else rng.choice(kinds)     # every kind at least once
        a, b = rng.randint(1, 4), rng.randint(1, 4)
        if kind == "STCS":
            out.append(("STCS", rng.choice([0, 1, 2, 2, rng.randint(3, 15)]), rng.getrandbits(8) & 0xF8 | 6))
        elif kind == "LDCS":
            out.append(("LDCS", rng.choice([0, 1, 2, rng.randint(3, 15)])))
        elif kind == "LDS":
            out.append(("LDS", rng.getrandbits(8 * a), a, b))
        elif kind == "STS":
            out.append(("STS", rng.getrandbits(8 * a), rng.getrandbits(8 * b), a, b))
        elif kind == "LD":
            out.append(("LD", rng.randint(0, 2), b, 1))
        elif kind == "ST":
            out.append(("ST", rng.randint(0, 2), b, [rng.getrandbits(8 * b)]))
        elif kind == "KEY":
            out.append(("KEY", rng.choice([driver.NVM_KEY, rng.getrandbits(64)])))
        elif kind == "REPEAT":                  # a count of 0: the next instruction is done once
            out.append(("REPEAT", 0, a))
        elif kind == "REPEAT+LD":
            b = min(b, longest // 2)
            times = rng.randint(2, longest // b)
            out.append(("REPEAT", times - 1, a))
            out.append(("LD", rng.randint(0, 1), b, times))
        else:
            times = rng.randint(2, 6)
            out.append(("REPEAT", times - 1, a))
            out.append(("ST", rng.randint(0, 1), b, [rng.getrandbits(8 * b) for _ in range(times)]))
    return out


def for_driver(i):
    kind = i[0]
    if kind == "STCS":
        return driver.stcs(i[1], i[2])
    if kind == "LDCS":
        return driver.ldcs(i[1])
    if kind == "LDS":
        return driver.lds(i[1], i[2], i[3])
    if kind == "STS":
        return driver.sts(i[1], i[2], i[3], i[4])
    if kind == "LD":
        return driver.ld(i[1], i[2], i[3])
    if kind == "ST":
        return driver.st(i[3], i[1], i[2])
    if kind == "KEY":
        return driver.key(i[1])
    return driver.repeat(i[1], i[2])


def number(data):
    """Bytes as the decoder prints them: one number, the first byte lowest."""
    return "0x" + "".join("%02x" % v for v in reversed(data))


def as_the_judge_prints(i, answer):
    """The line sigrok's decoder gives for an instruction and its answer."""
    kind = i[0]
    reg = lambda r: REGISTER.get(r, "r%d" % r)
    if kind == "STCS":
        return "STCS %s 0x%02x" % (reg(i[1]), i[2])
    if kind == "LDCS":
        return "LDCS %s %s" % (reg(i[1]), number(answer))
    if kind == "LDS":
        return "LDS 0x%0*x %s" % (2 * i[2], i[1], number(answer))
    if kind == "STS":
        return "STS 0x%0*x 0x%0*x" % (2 * i[3], i[1], 2 * i[4], i[2])
    if kind == "LD":
        return "LD %s %s" % (MODE[i[1]], " ".join(number(answer[k:k + i[2]]) for k in range(0, len(answer), i[2])))
    if kind == "ST":
        return "ST %s %s" % (MODE[i[1]], " ".join("0x%0*x" % (2 * i[2], v) for v in i[3]))
    if kind == "KEY":
        return "KEY 0x%016x" % i[1]
    return "REPEAT 0x%0*x" % (2 * i[2], i[1])


# ---- the bench ----------------------------------------------------------------
class Bench:
    def __init__(self, seed=0, divider=2, guard=2, source=SOURCE, spi=False, **device):
        self.sim = Sim(spi=spi)
        self.divider = divider
        fill = random.Random(seed ^ 0x5EED).getrandbits(32)
        self.dev = pdi_peer.PdiDevice(self.sim, DATA, PDI_CLK, guard=guard,
                                      fill=lambda a: (a * 0x9E3779B1 ^ fill) >> 13, **device)
        self.sim._pads = self.dev.pads
        self.sim.run(40)                        # the pads at rest, pulled high
        self.pdi = Pdi(self.sim.host, 0, DATA, PDI_CLK, CLK, CLK / (2 * divider),
                       prog=assemble(source)["avr_pdi"])

    def send(self, instructions, group=4, rng=None, **how):
        """In groups, as a host would, with the host silent for a random
        time between them. Returns the answers, a list for each."""
        answers = []
        for k in range(0, len(instructions), group):
            answers += self.pdi.send([for_driver(i) for i in instructions[k:k + group]], **how)
            if rng:
                self.sim.run(rng.choice([0, 1, 3, 50, 333]))
        self.sim.run(100 * self.divider)
        return answers

    def wires(self):
        return self.sim.line(PDI_CLK), self.dev.line()

    def judge(self, classes="cmd-data"):
        ck, data = self.wires()
        return decode(pack(ck, data), CLK, JUDGE, "avr_pdi=" + classes, channels=2)

    def errors(self):
        return self.judge("parity-err:stop-err")


def wire_is_strict(bench):
    """Section 32.3 for the programmer's side of the wire, or an AssertionError."""
    sim, ck = bench.sim, bench.sim.line(PDI_CLK)
    period = round(2 * bench.divider)
    first = ck.index(0)
    falls = [k for k in range(1, len(ck)) if ck[k - 1] and not ck[k]]
    rises = [k for k in range(1, len(ck)) if ck[k] and not ck[k - 1]]
    assert all(b - a == period for a, b in zip(falls, falls[1:])), "PDI_CLK is not steady"
    assert all(r - f == period // 2 for f, r in zip(falls, rises)) or period % 2, "PDI_CLK is not half high"
    assert len(ck) - falls[-1] <= period, "PDI_CLK stopped"
    out = [(o >> DATA) & 1 for o in sim.out]
    oe = [(e >> DATA) & 1 for e in sim.oe]
    for k in range(first + 1, len(ck)):
        if (oe[k] and out[k] != out[k - 1]) or oe[k] != oe[k - 1]:
            assert k in falls, "PDI_DATA changed %d clocks after PDI_CLK fell" % (k - max(f for f in falls if f < k))
    first_low = min(k for k in range(first, len(ck)) if oe[k] and not out[k])
    driven = oe.index(1)
    assert driven < first and all(oe[k] and out[k] for k in range(driven, first_low)), \
        "PDI_DATA not high before the first character"
    assert all(ck[:first]), "PDI_CLK (the reset pin) was low before PDI_DATA was high"
    assert sum(1 for r in rises if r < first_low) >= 16, "fewer than 16 cycles of PDI_CLK before the first character"
    return True


def check(bench, instructions, answers):
    """All three readings of one run."""
    dev = bench.dev
    sent = [c for i in instructions for c in for_driver(i)[0]]
    # the PDI model
    assert dev.enabled and not dev.errors and not dev.collisions
    assert dev.received == sent
    assert [x[0] for x in dev.log] == [i[0] for i in instructions]
    # the answers, as the chip took them
    flat = [c for a in answers for c in a]
    assert [byte for byte, _ in flat] == dev.sent and all(ok for _, ok in flat)
    assert [len(a) for a in answers] == [for_driver(i)[1] for i in instructions]
    # the judge
    assert bench.errors() == []
    assert bench.judge() == [as_the_judge_prints(i, [b for b, _ in a]) for i, a in zip(instructions, answers)]
    both = iter(dev.sent)
    on_the_wire = []
    for i in instructions:
        chars, n = for_driver(i)
        on_the_wire += chars + [next(both) for _ in range(n)]
    assert [int(x.split()[1], 16) for x in bench.judge("data-bit")] == on_the_wire
    assert wire_is_strict(bench)


# ---- the three contents ---------------------------------------------------------
@pytest.mark.parametrize("seed,guard", [(1, 2), (2, 8), (3, 128)])
def test_three_contents(seed, guard):
    """PDI_CLK at 10 MHz (a quarter of the chip's clock), the words through
    the store. Guard times of 2, 8 and 128 IDLE bits (128 is the PDI's own
    setting after reset)."""
    b = Bench(seed, divider=2, guard=guard)
    instructions = contents(seed)
    answers = b.send(instructions, rng=random.Random(seed))
    check(b, instructions, answers)
    kinds = {x.split()[0] for x in b.judge()}
    assert kinds == {"LDS", "STS", "LD", "ST", "LDCS", "STCS", "REPEAT", "KEY"}
    assert any(len(a) > 4 for a in answers)             # a repeated LD among them


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_through_the_host_port(seed):
    """The same without the store: the words written to the TX FIFO and the
    answers read from the RX FIFO, over SPI at an eighth of the chip's
    clock. The RX FIFO holds four characters and the host takes 17 us to
    fetch one, so this way is for answers of at most four characters, or
    for a slow PDI_CLK; here both (625 kHz). Characters are parted by IDLE
    bits whenever the host is late, which changes nothing."""
    b = Bench(seed, divider=32, guard=2, spi=True)
    instructions = contents(seed, n=7, longest=4)
    answers = b.send(instructions, store=False)
    check(b, instructions, answers)


def test_through_the_store_with_the_host_on_spi():
    """The store's way with the real host port between host and chip (SPI
    at an eighth of the chip's clock): PDI_CLK at 10 MHz, the characters of
    an instruction one IDLE bit apart, and an answer of 14 characters,
    which the RX FIFO of four could not hold for a host that needs 17 us
    to fetch one."""
    b = Bench(2, divider=2, guard=2, spi=True)
    instructions = contents(2, n=8) + [("REPEAT", 6, 1), ("LD", 1, 2, 7)]
    answers = b.send(instructions, group=20)
    check(b, instructions, answers)
    assert len(answers[-1]) == 14
    ck, data = b.wires()
    rises = [k for k in range(1, len(ck)) if ck[k] and not ck[k - 1]]
    starts, n = [], 0
    while n < len(rises):
        if data[rises[n]]:
            n += 1
        else:
            starts.append(n)
            n += 12
    gaps = [b_ - a for a, b_ in zip(starts, starts[1:])]
    sent = sum(len(for_driver(i)[0]) - 1 for i in instructions)
    assert gaps.count(13) >= sent       # the chip's characters: twelve bits and one IDLE bit, wherever one instruction's follow each other
    assert min(gaps) == 12              # the PDI's own follow each other without one, and are taken so


def test_slow():
    """PDI_CLK at 1 MHz (divider 20), with the PDI's guard time at 16."""
    b = Bench(4, divider=20, guard=16)
    instructions = contents(4, n=8)
    answers = b.send(instructions)
    check(b, instructions, answers)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_fastest_towards_the_pdi(seed):
    """PDI_CLK at 20 MHz, half the chip's clock (divider 1): instructions
    that are not answered."""
    b = Bench(seed, divider=1)
    instructions = contents(seed, answers=False)
    answers = b.send(instructions)
    check(b, instructions, answers)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_fastest_both_ways(seed):
    """PDI_CLK at 20 MHz with answers, for a PDI whose bit is on the pad one
    clock of the chip (25 ns) after PDI_CLK fell there. See the next test
    for what that condition is worth."""
    b = Bench(seed, divider=1, guard=2)
    instructions = contents(seed)
    answers = b.send(instructions, rng=random.Random(seed))
    check(b, instructions, answers)


@pytest.mark.parametrize("divider,delay,taken", [(1, 1, True), (1, 5, True), (1, 6, False),
                                                 (2, 1, True), (2, 10, True), (2, 11, False)])
def test_how_late_an_answer_may_be(divider, delay, taken):
    """`delay`: the clocks of the chip from a fall of PDI_CLK on the pad to
    the PDI's bit on the pad. The program reads PDI_DATA in the tick in
    which it makes PDI_CLK fall, and the chip sees a pad two clocks late; a
    bit that is later than that is read one cycle on, and since the program
    looks for the start bit cycle by cycle, the whole answer is then simply
    taken a cycle later. The limit comes at the other end: the chip sends
    its next character from three cycles after the answer's last stop bit,
    as it saw it, and a PDI five cycles late is still sending then. So: up
    to 5 clocks (125 ns) at 20 MHz, up to 10 (250 ns) at 10 MHz.
    What this bench cannot show: it counts in whole clocks, so the least
    delay is one clock, and a bit that changes just as the chip samples the
    pad is a matter for the pad's synchroniser, not for a model."""
    b = Bench(1, divider=divider, delay=delay)
    try:
        answers = b.send([("LDS", 0x1234, 2, 2), ("LDCS", 2), ("LDS", 0x12, 1, 4)], timeout=3000)
        good = [byte for a in answers for byte, _ in a] == b.dev.sent and all(ok for a in answers for _, ok in a)
    except TimeoutError:
        good = False
    assert good == taken


def test_parity_of_an_answer_is_reported():
    """A PDI that sends wrong parity: the host sees it for every character."""
    b = Bench(1, corrupt_answer_parity=True)
    answers = b.send([("LDS", 0x1234, 2, 4), ("LDCS", 2)])
    assert [byte for a in answers for byte, _ in a] == b.dev.sent
    assert not any(ok for a in answers for _, ok in a)
    assert b.errors() == ["Parity error"] * 5


# ---- BREAK ------------------------------------------------------------------------
def test_break_is_sent_but_the_judge_cannot_read_one():
    """Two BREAK characters before an instruction. The PDI model counts
    two (twelve low bits each, parted by high bits) and takes the
    instruction after them. sigrok's decoder at the pinned commit stops
    with an exception of its own at any BREAK, also at one drawn by hand
    with no chip involved: so the BREAK is not judged."""
    b = Bench(1)
    instructions = [("STCS", 1, 0x59), ("LDCS", 0)]
    answers = [a for a in b.pdi.send([for_driver(i) for i in instructions], breaks=2)]
    b.sim.run(100)
    assert b.dev.breaks == 2 and not b.dev.errors and [x[0] for x in b.dev.log] == ["STCS", "LDCS"]
    assert [byte for byte, _ in answers[1]] == b.dev.sent
    ck, data = b.wires()
    lows, run = [], 0
    for k in range(1, len(ck)):
        if ck[k] and not ck[k - 1]:                     # where PDI_CLK rises
            if data[k]:
                lows, run = lows + [run] if run else lows, 0
            else:
                run += 1
    assert lows[:2] == [12, 12]
    assert wire_is_strict(b)
    with pytest.raises(AssertionError, match="break_es"):
        b.judge()
    by_hand = [1] * 20 + [0] * 12 + [1] * 20             # a BREAK as figure 32-5 draws it
    with pytest.raises(AssertionError, match="break_es"):
        decode(pack([c for _ in by_hand for c in (0, 0, 1, 1)], [d for d in by_hand for _ in range(4)]),
               CLK, JUDGE, channels=2)


# ---- programs made wrong on purpose -----------------------------------------------
def wrong(source_from, source_to, seed=1, instructions=None):
    """The bench with a changed program, the same instructions through the
    store, and what the judge says: (bench, its lines or None if it stopped
    with an exception, its parity and stop bit errors or None, the lines
    that would be right)."""
    assert source_from in SOURCE
    b = Bench(seed, source=SOURCE.replace(source_from, source_to))
    instructions = instructions or contents(seed, n=10, answers=False)
    out = [w for i in instructions for w in driver.words(for_driver(i))]
    b.sim.host.store_write(0, out)
    b.sim.host.stream_tx(0, 0, len(out))
    b.sim.run(len(out) * 15 * 4 + 400)
    try:
        lines, errors = b.judge(), b.errors()
    except AssertionError:
        lines = errors = None
    return b, lines, errors, [as_the_judge_prints(i, []) for i in instructions]


def test_the_program_as_written_passes_the_same_bench():
    b, lines, errors, right = wrong("stop bit 1", "stop bit 1")
    assert lines == right and errors == [] and wire_is_strict(b) and not b.dev.errors


def test_wrong_parity():
    """The parity bit always 0 instead of the CRC unit's."""
    b, lines, errors, right = wrong("out pins, 1         side 0      ; L  the parity bit",
                                    "mov pins, null      side 0      ; L  the parity bit")
    assert "Parity error" in errors and lines != right
    assert b.dev.errors and b.dev.errors[0].startswith("parity error")


def test_wrong_stop_bits():
    """Both stop bits low (the line stays low until the next character).
    With the bytes of this test the judge reports stop bit errors; then,
    since the line is low for good after the last character, it meets a
    BREAK and stops with its exception: either way nothing is accepted."""
    b, lines, errors, right = wrong("mov pins, !null     side 0      ; L  stop bit 1",
                                    "mov pins, null      side 0      ; L  stop bit 1",
                                    instructions=[("STCS", 2, 0xFF), ("STS", 0xFFFF, 0xFF, 2, 1)])
    assert lines is None or ("Stop bit error" in errors and lines != right)
    assert b.dev.errors and b.dev.errors[0].startswith("frame error")
    ck, data = b.wires()
    cut = len(data) - data[::-1].index(1) - 40           # the same wire without its endless low end
    errors = decode(pack(ck[:cut], data[:cut]), CLK, JUDGE, "avr_pdi=stop-err:cmd-data", channels=2)
    assert "Stop bit error" in errors and not [x for x in errors if x in right]


def test_wrong_number_of_bits():
    """Seven data bits a character."""
    b, lines, errors, right = wrong(
        "jmp x-- bit         side 1      ; H\n    out pins, 1         side 0      ; L  the last data bit",
        "jmp x-- bit         side 1      ; H\n    nop                 side 0      ; L  the last data bit")
    assert lines != right
    assert b.dev.received != [c for i in contents(1, n=10, answers=False) for c in for_driver(i)[0]]


def test_wrong_bit_order():
    """Bit 7 first: the setting, not the program (the OSR shifting left)."""
    b = Bench(1)
    from mimic import regs as R
    reg = R.sm_reg(0, R.SM_SHIFTCTRL)
    b.sim.host.bus.write(reg, b.sim.host.bus.read(reg) & ~(1 << R.SHIFTCTRL_OUT_SHIFTDIR_LSB))
    instructions = contents(1, n=10, answers=False)
    out = [w for i in instructions for w in driver.words(for_driver(i))]
    b.sim.host.store_write(0, out)
    b.sim.host.stream_tx(0, 0, len(out))
    b.sim.run(len(out) * 15 * 4 + 400)
    try:
        assert b.judge() != [as_the_judge_prints(i, []) for i in instructions]
    except AssertionError as e:
        assert "break_es" in str(e)                     # (or the judge stopped at a run of low bits)


def test_wrong_edge():
    """PDI_CLK upside down: PDI_DATA then changes where PDI_CLK rises. The
    judge and the PDI model see one sample a clock, in which PDI_CLK and
    PDI_DATA change together, and both read it as if nothing were wrong.
    The strict reading of the wire is there for this."""
    source = SOURCE.replace("side 1", "side X").replace("side 0", "side 1").replace("side X", "side 0")
    b = Bench(1, source=source)
    instructions = contents(1, n=10, answers=False)
    b.send(instructions)
    with pytest.raises(AssertionError, match="PDI_DATA changed"):
        wire_is_strict(b)
    assert b.judge() == [as_the_judge_prints(i, []) for i in instructions]     # the judge alone would have passed it


# ---- the second role: the chip as the PDI (a part of it) ----------------------------
DEVICE = assemble(SOURCE)["pdi_device"]


def device_bench(seed, half, n=12, source=SOURCE, image=driver.character, before=None, turn=1, rounds=4000):
    """A programmer (`pdi_peer.PdiProgrammer`, PDI_CLK of 2 * half clocks)
    reads `n` bytes at addresses drawn from the seed out of a memory image
    drawn from the seed. Returns (programmer, addresses, memory, the
    judge's lines, its errors, the bench)."""
    rng = random.Random(seed)
    memory = [rng.getrandbits(8) for _ in range(1024)]
    addresses = [rng.randrange(1024) for _ in range(n - 2)] + [0, 1023]
    sim = Sim()
    programmer = pdi_peer.PdiProgrammer(sim, DATA, PDI_CLK, half, turn)
    sim._pads = programmer.pads
    real, driver.character = driver.character, image
    try:
        driver.PdiDevice(sim.host, memory, 0, DATA, prog=assemble(source)["pdi_device"])
    finally:
        driver.character = real
    if before:
        before(programmer)
    for a in addresses:
        programmer.queue(driver.lds(a, 2, 1)[0], 1)
    for _ in range(rounds):
        if not programmer.busy():
            break
        sim.run(200)
    sim.run(100)
    wave = pack(programmer.ck_wave, programmer.wire_wave)
    try:
        lines = decode(wave, CLK, JUDGE, "avr_pdi=cmd-data", channels=2)
        errors = decode(wave, CLK, JUDGE, "avr_pdi=parity-err:stop-err", channels=2)
    except AssertionError:
        lines = errors = None
    return programmer, addresses, memory, lines, errors, sim


def device_is_right(programmer, addresses, memory, lines, errors, sim, half):
    assert not programmer.busy() and programmer.collisions == 0
    assert programmer.answers == [[(memory[a], True, True)] for a in addresses]
    assert all(g >= 2 for g in programmer.guard)                # guard time: two IDLE bits at the least
    assert errors == []
    assert lines == ["LDS 0x%04x 0x%02x" % (a, memory[a]) for a in addresses]
    # the chip changes PDI_DATA only while PDI_CLK is low, at least a clock before it rises
    ck = programmer.ck_wave
    pad = [(o & 1, e & 1) for o, e in zip(sim.out, sim.oe)]
    late = [k - max(f for f in range(k, 0, -1) if ck[f - 1] and not ck[f])
            for k in range(1, len(pad)) if pad[k] != pad[k - 1] and (pad[k][1] or pad[k - 1][1])]
    assert late and max(late) <= half - 2, "PDI_DATA changes %d clocks after PDI_CLK fell" % max(late)
    return True


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_second_role_reads_from_the_store(seed):
    """PDI_CLK at 3.33 MHz (twelve clocks of the chip). The chip's bit is
    on the pad four clocks after PDI_CLK fell (two of the pad's
    synchroniser, one of `wait`, one of `out`), two before it rises."""
    r = device_bench(seed, half=6)
    assert device_is_right(*r, half=6)


def test_second_role_slow():
    """At 250 kHz, with the guard time at its two IDLE bits exactly."""
    r = device_bench(4, half=80, n=5)
    assert device_is_right(*r, half=80)
    assert set(r[0].guard) == {2}


def test_second_role_too_fast():
    """At 4 MHz (ten clocks) the bit comes a clock before PDI_CLK rises at
    the programmer, which this bench's programmer takes as too late."""
    programmer, addresses, memory, lines, errors, sim = device_bench(1, half=5)
    assert programmer.answers != [[(memory[a], True, True)] for a in addresses]


def test_second_role_starts_again_when_the_clock_stops():
    """One stray character, then PDI_CLK stops for 150 us: the watchdog
    takes the program back to its start, and the instructions after the
    stop are answered. (Without the stop they are not: the next test. The
    judge has no notion of a PDI that switched off, so it is not asked.)"""
    def stray(programmer):
        programmer.queue([0x04], 0)
        programmer.stop_clock(6000)
    programmer, addresses, memory, lines, errors, sim = device_bench(5, half=8, n=6, before=stray)
    assert programmer.answers == [[(memory[a], True, True)] for a in addresses] and not programmer.collisions


def test_second_role_out_of_step_without_the_stop():
    def stray(programmer):
        programmer.queue([0x04], 0)
    programmer, addresses, memory, lines, errors, sim = device_bench(5, half=8, n=6, before=stray, rounds=60)
    assert programmer.busy() or programmer.answers != [[(memory[a], True, True)] for a in addresses]


def test_second_role_wrong_image():
    """The memory image without its parity bits: the judge reports it."""
    programmer, addresses, memory, lines, errors, sim = device_bench(
        1, half=6, image=lambda byte: byte | 3 << 9)
    assert errors and set(errors) == {"Parity error"}
    assert any(not ok for a in programmer.answers for _, ok, _ in a)


def test_second_role_wrong_guard():
    """The start bit three falls of PDI_CLK early: no guard time, or a
    start bit while the programmer still sends its stop bits."""
    programmer, addresses, memory, lines, errors, sim = device_bench(
        1, half=6, n=4, source=SOURCE.replace("    set x, 4\nguard:", "    set x, 1\nguard:"), rounds=60)
    assert programmer.collisions or min(programmer.guard) < 2
