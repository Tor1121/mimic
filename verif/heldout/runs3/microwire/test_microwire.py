"""Run with sigrok-cli and SIGROKDECODE_DIR pointing at the pinned decoders."""
import random
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(SW), str(SW / "tests"), str(HERE)]

from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode, pack
from driver import Microwire, NM93C06A, target

SOURCE = (HERE / "microwire.pio").read_text()
PROGRAMS = assemble(SOURCE)
DI, SK, CS, DO = range(4)
CLOCK = 40_000_000
rng = random.Random(452)
CASES = [(a, rng.getrandbits(16)) for a in rng.sample(range(16), 3)]


def bench(programs=PROGRAMS, spi=False):
    # Feed the actual driven pads back to the input synchronizers. A weak
    # pull-up makes a missing response distinguishable from the dummy zero.
    def pads():
        if not sim.out:
            return 8
        return (sim.out[-1] & sim.oe[-1]) | (8 & ~sim.oe[-1])

    sim = Sim(pads=pads, spi=spi)
    bus = Microwire(sim.host, 0, programs["microwire"])
    target(sim.host, 1, programs["microwire_target"], [0xffff] * 16)
    return sim, bus


def decoded(sim):
    samples = pack(*(sim.line(p) for p in (CS, SK, DI, DO)))
    lines = decode(samples, CLOCK, "microwire:cs=0:sk=1:si=2:so=3", channels=4)
    # Keep every annotation. The start is separate from SI. SO is the
    # peripheral's output AFTER each rising edge (except the start).
    frames = []
    for line in lines:
        if line == "Start bit":
            frames.append(["1", ""])
        elif line in ("SI bit: 0", "SI bit: 1"):
            frames[-1][0] += line[-1]
        elif line in ("SO bit: 0", "SO bit: 1"):
            frames[-1][1] += line[-1]
        else:
            pytest.fail("unexpected decoder annotation " + line)
    print("sigrok (start+SI, SO)", frames)
    return frames


def check_frames(got, expected):
    assert got == expected, "decoded content differs"


def read_frame(addr, data):
    # Seven pulled-up SO bits, dummy 0 at A0, then D15..D0. The
    # controller clocks once more to sample D0, which remains driven.
    return [f"11000{addr:04b}" + "0" * 17, f"11111110{data:016b}{data & 1}"]


def edges(wave, level):
    return [i for i in range(1, len(wave)) if wave[i] == level != wave[i - 1]]


def timing(sim, lengths, half):
    cs, sk, di = (sim.line(p) for p in (CS, SK, DI))
    starts, ends = edges(cs, 1), edges(cs, 0)
    assert len(starts) == len(ends) == len(lengths)
    rises, falls = [], []
    for start, end, count in zip(starts, ends, lengths):
        # One half-period for CS before DI and one after the last fall.
        assert end - start == (2 * count + 2) * half
        rises.extend(range(start + 2 * half, end, 2 * half))
        falls.extend(range(start + 3 * half, end, 2 * half))
        assert not di[start] and not di[end]
    assert edges(sk, 1) == rises and edges(sk, 0) == falls
    changes = set(edges(di, 1) + edges(di, 0))
    assert changes <= set(falls + [s + half for s in starts])
    assert all((oe & 7) == 7 for oe in sim.oe[starts[0]:ends[-1]])
    return starts, ends, rises


@pytest.mark.parametrize("addr,data", CASES)
def test_write_and_read(addr, data):
    sim, bus = bench()
    chip = NM93C06A(bus)
    chip.enable()
    chip.write(addr, data)
    chip.enable(False)
    assert chip.read(addr) == data
    assert sim.host.store_read(0, 16) == [data if a == addr else 0xffff for a in range(16)]
    starts, ends, rises = timing(sim, [9, 25, 9, 26], 80)
    assert 400_000 <= starts[2] - ends[1] <= 1_200_000  # tE/W = 10..30 ms
    assert starts[3] - ends[2] >= 160
    drive = [(v >> DO) & 1 for v in sim.oe]
    assert len(edges(drive, 1)) == len(edges(drive, 0)) == 1
    assert rises[-18] < drive.index(1) < rises[-18] + 80
    assert ends[-1] < edges(drive, 0)[0] < ends[-1] + 10
    # Check the values at the sampling edges independently of sigrok.
    do = sim.line(DO)
    assert "".join(str(do[i]) for i in rises[-17:]) == f"0{data:016b}"
    check_frames(decoded(sim), [
        ["100110000", "1" * 8],
        [f"10100{addr:04b}{data:016b}", "1" * 24],
        ["100000000", "1" * 8],
        read_frame(addr, data),
    ])


@pytest.mark.parametrize("role", ["controller", "target"])
def test_bad_program(role):
    # Consume two bits per clock in just one of the two programs. Keep
    # both the submitted command and the reference answer unchanged.
    addr, data = CASES[0]
    controller, peripheral = SOURCE.split(".program microwire_target")
    if role == "controller":
        controller = controller.replace("out pins, 1", "out pins, 2")
    else:
        peripheral = peripheral.replace("out pins, 1", "out pins, 2")
    programs = assemble(controller + ".program microwire_target" + peripheral)
    sim, bus = bench(programs)
    sim.host.store_write(addr, [data])
    bus.transfer((0x180 | addr) << 17, 26)
    got = decoded(sim)
    assert len(got) == 1 and len(got[0][0]) == 26
    with pytest.raises(AssertionError, match="decoded content differs"):
        check_frames(got, [read_frame(addr, data)])


def test_protection_and_leading_zeros():
    sim, bus = bench(spi=True)
    chip = NM93C06A(bus)
    for enabled_then_disabled in (False, True):
        if enabled_then_disabled:
            chip.enable()
            chip.enable(False)
        # A disabled WRITE does not start a programming cycle.
        bus.transfer(0x1401234, 25)
        assert sim.host.store_read(0, 1) == [0xffff]
        # Three leading zeros before a READ, A5:A4 are don't-care.
        assert bus.transfer(0x1b0 << 17, 29) & 0x1ffff == 0xffff


def test_variable_lengths():
    # A wire from DI to DO lets the controller exercise both shifters,
    # including the crossing between FIFO words, at divider one.
    sim = Sim(pads=lambda: (sim.out[-1] & 1) << DO if sim.out else 0)
    bus = Microwire(sim.host, 0, PROGRAMS["microwire"], divider=1)
    lengths = range(1, 65)
    rand = random.Random(452)
    for n in lengths:
        value = rand.getrandbits(n)
        assert bus.transfer(value, n) == value
    timing(sim, lengths, 4)


@pytest.mark.parametrize("prefix,width,divider", [
    ("1", 35, 10),   # MM545X in Table I, 500 kHz
    ("11", 20, 8),   # DS8908 in Table I, 625 kHz
    ("1", 63, 1),    # generic link only, 5 MHz
])
def test_output(prefix, width, divider):
    # DO has no driver here. Include the real host SPI transfer times.
    sim = Sim(spi=True)
    bus = Microwire(sim.host, 0, PROGRAMS["microwire"], divider=divider)
    rand = random.Random(452)
    data = [prefix + format(rand.getrandbits(width), f"0{width}b") for _ in range(3)]
    for bits in data:
        assert bus.transfer(int(bits, 2), len(bits)) == 0
    timing(sim, [len(b) for b in data], 4 * divider)
    check_frames(decoded(sim), [[b, "0" * (len(b) - 1)] for b in data])


def test_other_commands():
    # Check the controller's remaining AN-452 encodings. These three
    # operations have no implementation in the volatile target.
    sim = Sim()
    chip = NM93C06A(Microwire(sim.host, 0, PROGRAMS["microwire"]))
    chip.enable()
    chip.erase(7)
    chip.erase_all()
    chip.write_all(0x5aa5)
    starts, ends, _ = timing(sim, [9, 9, 9, 25], 80)
    for start, end in zip(starts[2:] + [len(sim.out)], ends[1:]):
        assert 400_000 <= start - end <= 1_200_000
    check_frames(decoded(sim), [
        ["100110000", "0" * 8],
        ["111000111", "0" * 8],
        ["100100000", "0" * 8],
        ["1000100000101101010100101", "0" * 24],
    ])
