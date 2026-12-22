"""IRP 2024-12-27. IRP_JAR must point at the pinned all-dependencies jar."""

from dataclasses import dataclass
import hashlib
from itertools import groupby
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[3] / "sw")]

from mimic.asm import assemble
from mimic.sim import Sim

import driver

SOURCE = (HERE / "humax_4phase.pio").read_text()
FROZEN = ((20, 27, 50), (23, 62, 70), (44, 30, 106))
JAR_HASH = "bd65fa947bf0698fc0c9eed50ad8ed2e300fae8c8bbbf33e71219956fb2b494e"


def drawn(i):
    def field(name, size):
        seed = f"round4:Humax 4Phase:{i}:{name}".encode("utf-8")
        return int.from_bytes(hashlib.sha256(seed).digest(), "big") % size

    return field("D", 64), field("S", 64), field("F", 128)


@pytest.fixture(scope="module")
def jar():
    assert tuple(map(drawn, range(3))) == FROZEN and len(set(FROZEN)) == 3
    path = Path(os.environ["IRP_JAR"]).resolve()
    assert hashlib.sha256(path.read_bytes()).hexdigest() == JAR_HASH
    version = subprocess.run(["java", "-version"], capture_output=True, text=True,
                             check=True, timeout=15)
    assert 'version "21.' in version.stderr
    return str(path)


@dataclass
class Capture:
    signal: bytearray
    runs: list
    periods: list
    hz: int
    host: object
    output: str


def transmit(source, clk, fields):
    sim = Sim(spi=True)
    driver.send(sim.host, assemble(source), clk, fields, receive=True)
    pads = bytearray()
    # Bound trace memory. Copy every clock, including the SPI setup and
    # post-release guard. Do not advance or modify the model between chunks.
    chunk = 65536
    for _ in range(0, clk // 5, chunk):
        sim.run(chunk)
        pads.extend(v >> driver.ENVELOPE & 7 for v in sim.out)
        for trace in (sim.out, sim.oe, sim.pc, sim.inp):
            trace.clear()
    return pads, sim.host


def nearest(num, den):
    return (2 * num + den) // (2 * den)


def measure(pads, clk):
    # 1 = mark, 3 = mark with carrier high, 4 = done. No input fields
    # or nominal timings enter either measurement.
    assert set(pads) == {0, 1, 3, 4}
    start = next(i for i, p in enumerate(pads) if p & 1)
    end = pads.index(4)
    assert not any(pads[:start]) and pads.count(4) == len(pads) - end
    signal = pads[start:end]
    runs = [sum(1 for _ in g) for _, g in groupby(signal, lambda p: p & 1)]
    assert len(runs) % 2 == 0
    periods = []
    pos = 0
    for mark, space in zip(runs[::2], runs[1::2]):
        # Both rises must be strictly inside the same mark. A gate edge
        # may clip either end of a pulse.
        rises = [i for i in range(pos + 1, pos + mark)
                 if signal[i] == 3 and signal[i - 1] == 1]
        assert len(rises) >= 2
        periods.extend(b - a for a, b in zip(rises, rises[1:]))
        pos += mark + space
    hz = nearest(clk * len(periods), sum(periods))
    us = [nearest(n * 1_000_000, clk) for n in runs]
    assert min(us) > 0
    print("start/end", start, end, "periods", len(periods), sum(periods),
          min(periods), max(periods), "Hz", hz, "us", us, flush=True)
    return signal, runs, periods, hz, us


def decode(jar, file, hz, us):
    file.write_text(" ".join(map(str, us)) + "\n")
    result = subprocess.run(
        ["java", "-jar", jar, "decode", "--strict", "--keep-defaulted",
         "--protocol", "Humax 4Phase", "--frequency", str(hz), "--input", str(file)],
        capture_output=True, text=True, check=True, timeout=60)
    print("stdout", repr(result.stdout), "stderr", repr(result.stderr), flush=True)
    return result.stdout


def check_envelope(runs, clk, fields):
    """Invert measured runs using the four IRP alternatives, independently of TX."""
    unit = clk * 105 // 1_000_000
    extent = clk * 95 // 1000
    d, s, f = fields
    elapsed = 0
    cells = ""
    toggles = []
    for i, length in enumerate(runs):
        # Consume only data cells here. The rest of an extent must be low.
        data = min(length, 48 * unit - elapsed)
        assert data >= 0 and data % unit == 0
        cells += ("-" if i % 2 else "+") * (data // unit)
        elapsed += length
        if data < length:
            assert i % 2 and elapsed == extent
            assert len(cells) == 48 and cells[:4] == "++--"
            symbols = ("--++", "---+", "+---", "++--")
            bits = "".join(f"{symbols.index(cells[k:k+4]):02b}" for k in range(4, 48, 4))
            assert bits[:6] == f"{d:06b}" and bits[6:12] == f"{s:06b}"
            toggles.append(int(bits[12:14], 2))
            assert bits[14:21] == f"{f:07b}" and bits[21] != bits[20]
            cells, elapsed = "", 0
    assert not elapsed and toggles == [0, 1]


def check_carrier(signal, periods, clk, hz):
    # SM2 reads IRQs on even clocks and writes on odd clocks. A change
    # on either clock 2k or 2k+1 appears on clock 2k+3. The leader begins
    # two SM0 ticks after enable, with the same gate latency.
    half256 = nearest(clk * 256, 112_000)
    offset = 2 * (clk // 200_000)
    phase_errors = []
    for j, level in enumerate(signal):
        if not level:
            continue
        elapsed = j + offset
        # Last oscillator tick strictly before the corresponding IRQ read.
        read_clock = (elapsed & ~1) + 2
        n = (read_clock * 256 - 1) // half256
        assert level == (1 if n % 2 else 3)
        if j and signal[j - 1] and signal[j - 1] != level:
            phase_errors.append(elapsed - n * clk / 112_000)
    worst = max(abs(p - clk / 56_000) for p in periods)
    print("period error", worst, "edge error", min(phase_errors), max(phase_errors))
    assert worst < 2 and abs(hz - 56_000) <= 10


@pytest.fixture(scope="module", params=[40_000_000, 5_600_000])
def clk(request):
    return request.param


@pytest.fixture(scope="module", params=range(3))
def case(request, clk, jar, tmp_path_factory):
    fields = FROZEN[request.param]
    assert SOURCE.count("jmp sym11") == 1
    wrong = SOURCE.replace("jmp sym11", "jmp sym00")
    captures = []
    directory = tmp_path_factory.mktemp(f"humax-{clk}-{request.param}")
    for name, source in (("good", SOURCE), ("bad", wrong)):
        print(name, fields, clk, flush=True)
        pads, host = transmit(source, clk, fields)
        signal, runs, periods, hz, us = measure(pads, clk)
        output = decode(jar, directory / (name + ".txt"), hz, us)
        captures.append(Capture(signal, runs, periods, hz, host, output))
    return fields, captures


def test_pads(case, clk):
    fields, captures = case
    check_envelope(captures[0].runs, clk, fields)
    assert captures[0].runs != captures[1].runs
    for c in captures:
        check_carrier(c.signal, c.periods, clk, c.hz)


def test_receiver(case):
    fields, captures = case
    good, bad = [driver.received(c.host) for c in captures]
    print("loopback", good, bad)
    assert good == fields and bad != fields


def matches(capture, fields, clk):
    """Require unambiguous coverage and compare every named result."""
    rows = [line.strip() for line in capture.output.splitlines() if line.strip()]
    if not rows:
        return False
    expected = dict(zip("DSF", fields))
    covered = frames = 0
    readings = []
    for line in rows:
        reading = re.fullmatch(
            r"Humax 4Phase:\s*\{([^{}]+)\},?\s*beg=(\d+),\s*end=(\d+),\s*reps=(\d+)",
            line)
        assert reading, f"unexpected or ambiguous decode: {capture.output!r}"
        pairs = re.findall(r"\b(\w+)\s*=\s*(\d+)\b", reading[1])
        assert len(pairs) == 3 and {k for k, _ in pairs} == set(expected), line
        readings.append({k: int(v) for k, v in pairs})
        begin, end, count = map(int, reading.groups()[1:])
        assert begin == covered and begin <= end < len(capture.runs), capture.output
        assert count in (1, 2) and sum(capture.runs[begin:end+1]) == count * clk * 95 // 1000
        covered = end + 1
        frames += count
    assert frames == 2 and covered == len(capture.runs), capture.output
    return all(values == expected for values in readings)


def test_judge(case, clk):
    fields, captures = case
    good, bad = [matches(c, fields, clk) for c in captures]
    assert good and not bad, f"expected tuple {fields}: original={good}, changed={bad}"
