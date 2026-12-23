"""Check complete XMP presses on Sim pads and pass the captures to the jar."""

from hashlib import sha256
from itertools import groupby
import os
from pathlib import Path
import re
import subprocess

import pytest

from mimic import asm, regs
from mimic.sim import Sim

import driver

SOURCE = Path(__file__).with_name("xmp.pio").read_text()
JAR_SHA = "bd65fa947bf0698fc0c9eed50ad8ed2e300fae8c8bbbf33e71219956fb2b494e"
FIELDS = ("F", "D", "S", "OEM")
FROZEN = ((48639, 96, 92, 159), (21731, 98, 78, 51), (11506, 89, 14, 210))


def inputs(i):
    def draw(name):
        digest = sha256(f"round4:XMP:{i}:{name}".encode()).digest()
        return int.from_bytes(digest, "big") % (65536 if name == "F" else 256)

    values = tuple(map(draw, FIELDS))
    assert values == FROZEN[i] and len(set(FROZEN)) == 3
    return dict(zip(FIELDS, values))


def capture(clk, data, broken):
    source = SOURCE
    if broken:
        source = source.replace("jmp x-- space_loop [3]", "jmp x-- space_loop [2]")
        assert source != SOURCE
    programs = asm.assemble(source)
    sim = Sim(spi=True)
    driver.start(sim.host, programs["xmp_tx"], driver.press_words(**data), clk,
                 programs["xmp_rx"])
    # Sim records every clock, including those spent on host transactions.
    for _ in range(50):
        sim.run(clk // 100)
        if sim.out[-1] & (1 << driver.DONE):
            break
    else:
        pytest.fail("no end-of-press strobe within 500 ms")

    # Lossless run lengths on the three contiguous output pads. The rising
    # edge of DONE is the exclusive endpoint, even if the last space is wrong.
    runs = [(level >> driver.CARRIER, sum(1 for _ in samples))
            for level, samples in groupby(sim.out)]
    assert runs[0][0] == 0 and runs[-1][0] == 4
    assert all(level < 4 for level, _ in runs[1:-1])
    status = sim.bus.read(regs.FDEBUG)
    assert sim.host.stream_left() == (0, False)
    rx_left = sim.host.stream_left(rx=True)
    rx = sim.host.store_read(driver.RX_BASE, 288 - rx_left[0])
    return runs[1:-1], status, rx


def measure(runs, clk):
    envelope, periods = [], []
    for mark, group in groupby(runs, key=lambda run: run[0] & 2):
        t = 0
        rises = []
        for level, length in group:
            if level & 1:
                rises.append(t)
            t += length
        envelope.append(t)
        if mark:
            periods.extend(b - a for a, b in zip(rises, rises[1:]))
    hz = (clk * len(periods) + sum(periods) // 2) // sum(periods)
    return envelope, periods, hz


@pytest.fixture(scope="session")
def jar():
    path = Path(os.environ["IRP_JAR"])
    assert sha256(path.read_bytes()).hexdigest() == JAR_SHA
    version = subprocess.check_output(["java", "-version"], stderr=subprocess.STDOUT,
                                      text=True, timeout=10)
    assert re.search(r'version "21[."]', version), version
    return path


def judge(jar, path, line, hz):
    path.write_text(line + "\n")
    result = subprocess.run(
        ["java", "-jar", str(jar), "decode", "--strict", "--keep-defaulted",
         "--protocol", "XMP", "--frequency", str(hz), "--input", str(path)],
        capture_output=True, text=True, timeout=60)
    print(path.name, hz, "Hz", result.returncode, "stdout", repr(result.stdout),
          "stderr", repr(result.stderr), flush=True)
    result.check_returncode()
    assert not result.stderr
    return result.stdout


def compare(jar, folder, name, envelope, clk, hz, data, broken):
    us = [(length * 1_000_000 + clk // 2) // clk for length in envelope]
    assert min(us) > 0
    plain = " ".join(map(str, us))
    # Preserve the flat-file miss. The CLI treats a lone sequence as intro.
    flat = judge(jar, folder / (name + "-flat.txt"), plain, hz)
    # 'decode --describe' documents [] for multiple raw sequences on a
    # single line. Separate at the first longest measured space. Never
    # supply a duration, bit, frame length or expected field to the capture.
    spaces = envelope[1::2]
    split = 2 * (spaces.index(max(spaces)) + 1)
    tokens = plain.split()
    line = " ".join(["[", *tokens[:split], "]", "[", *tokens[split:], "]"])
    assert [int(t) for t in line.split() if t not in ("[", "]")] == us
    output = judge(jar, folder / (name + ".txt"), line, hz)
    assert split == 36 and len(us) == 72
    assert flat == "\n", flat
    if broken:
        assert output == "\n", f"fault still decoded: {output!r}"
    else:
        # Strict intro + repeat gives one decode for the whole press.
        # Full match rejects extra frames, duplicate fields and ambiguity.
        match = re.fullmatch(r"\s*XMP: \{F=(\d+),D=(\d+),S=(\d+),OEM=(\d+)\}\s*", output)
        assert match, f"missing or ambiguous XMP: {output!r}"
        assert dict(zip(FIELDS, map(int, match.groups()))) == data


def expected_spaces(F, D, S, OEM):
    """Direct IRP expressions, independent of the driver's digit sums."""
    c1 = -(S + (S >> 4) + 15 + OEM + (OEM >> 4) + D + (D >> 4)) & 15
    for t in (0, 8):
        c2 = -(S + (S >> 4) + t + F + (F >> 4) + (F >> 8) + (F >> 12)) & 15
        first = f"{S >> 4:X}{c1:X}{S & 15:X}F{OEM:02X}{D:02X}"
        second = f"{S >> 4:X}{c2:X}{t:X}{S & 15:X}{F:04X}"
        for group, trailer in ((first, 13800), (second, 80400)):
            for digit in group:
                n = int(digit, 16)
                yield 1449 if n == 5 else 760 + 136 * n
            yield trailer


def check_pads(runs, envelope, periods, hz, clk, data, broken):
    tick = clk // 4_000_000
    expected = []
    for gap in expected_spaces(**data):
        expected.extend([840 * tick, (3 * gap + 2 if broken else 4 * gap) * tick])
    assert envelope == expected
    # Every high and low run on the joint pads, including the truncated
    # eighth low and every intervening dark interval. Rise times round
    # independently to nearest tick from the start of each mark.
    rises = [(k * 4_000_000 + 19000) // 38000 for k in range(8)]
    burst = []
    for start, end in zip(rises, rises[1:] + [840]):
        burst.extend([(3, 53 * tick), (2, (end - start - 53) * tick)])
    assert runs == [run for gap in expected[1::2] for run in burst + [(0, gap)]]
    assert len(periods) == 36 * 7 and abs(hz - 38000) <= 10
    errors = [p - clk / 38000 for p in periods]
    print("frame clocks", sum(envelope[:36]), sum(envelope[36:]),
          "period errors", min(errors), max(errors), flush=True)


CASES = [(mhz, i) for mhz in (4, 40) for i in range(3)]


@pytest.fixture(scope="module", params=CASES, ids=[f"{m}MHz-i{i}" for m, i in CASES])
def press(request):
    mhz, i = request.param
    clk, data = mhz * 1_000_000, inputs(i)
    return clk, data, f"{mhz}MHz-i{i}", capture(clk, data, False)


def test_transmit(jar, press, tmp_path):
    clk, data, name, (runs, status, _) = press
    envelope, periods, hz = measure(runs, clk)
    compare(jar, tmp_path, name, envelope, clk, hz, data, False)
    check_pads(runs, envelope, periods, hz, clk, data, False)
    assert status & 0x11010101 == 0


def test_receiver(press):
    _, data, name, (_, status, samples) = press
    assert status & 0x22020202 == 0
    assert len(samples) == 288
    recovered = driver.receive(samples)
    print(name, "RX", recovered, flush=True)
    assert recovered == data


def test_wrong_program(jar, press, tmp_path):
    clk, data, name, _ = press
    runs, status, rx = capture(clk, data, True)
    envelope, periods, hz = measure(runs, clk)
    compare(jar, tmp_path, name + "-bad", envelope, clk, hz, data, True)
    check_pads(runs, envelope, periods, hz, clk, data, True)
    assert status & 0x11010101 == 0
