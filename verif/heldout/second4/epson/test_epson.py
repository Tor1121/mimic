"""Pad-to-file Epson test. Set IRP_JAR to the pinned standalone release."""
import hashlib
import os
from pathlib import Path
import re
import subprocess

import pytest

from mimic.sim import Sim
from . import driver

JAR_HASH = "bd65fa947bf0698fc0c9eed50ad8ed2e300fae8c8bbbf33e71219956fb2b494e"
NAMES = "D S OBC T1 T2 F1 F2".split()
FROZEN = [(211, 155, 7, 0, 0, 3, 0),
          (246, 22, 21, 2, 0, 1, 2),
          (140, 173, 37, 1, 1, 0, 1)]


def test_freeze():
    samples = []
    i = 0
    while len(samples) < 3:
        values = []
        for name, high in zip(NAMES, (255, 255, 63, 3, 3, 3, 3)):
            seed = f"round4:Epson:{i}:{name}".encode("utf-8")
            values.append(int.from_bytes(hashlib.sha256(seed).digest(), "big") % (high + 1))
        if tuple(values) not in samples:
            samples.append(tuple(values))
        i += 1
    assert samples == FROZEN


def capture(sim, mhz):
    """Return edge times relative to the first mark and the measured end."""
    env, ir = [], []
    last = 0
    now = 0
    while now < mhz * 600000:
        sim.run(32768)
        for sample in sim.out:
            if sample & (1 << driver.DONE):
                assert env and not sample & (3 << driver.ENV)
                return env + [now], ir
            change = last ^ sample
            if change & (1 << driver.ENV):
                env.append(now)
            if change & (1 << driver.IR):
                ir.append(now)
            last = sample
            if env:
                now += 1
        # Discard only samples already consumed. Sim traces every chip clock.
        for trace in (sim.out, sim.oe, sim.inp, sim.pc):
            trace.clear()
        if not env:
            raise AssertionError("no start in first block")
    raise AssertionError("no end strobe")


def measure(env, ir, mhz, path):
    lengths = [b - a for a, b in zip(env, env[1:])]
    usec = [(2 * n + mhz) // (2 * mhz) for n in lengths]
    assert usec and min(usec) > 0 and len(usec) % 2 == 0
    path.write_text(" ".join(map(str, usec)) + "\n")
    # Use every rise-to-rise interval within each mark.
    periods = []
    for start, stop in zip(env[::2], env[1::2]):
        rises = [t for t in ir[::2] if start <= t < stop]
        periods.extend(b - a for a, b in zip(rises, rises[1:]))
    hz = mhz * 1000000 * len(periods) / sum(periods)
    print(f"clocks={env[-1]} runs={len(lengths)} pulses={len(ir)//2} "
          f"periods={len(periods)} span={sum(periods)} hz={hz:.6f}", flush=True)
    return round(hz), lengths


def judge(jar, path, hz):
    cmd = ["java", "-jar", str(jar), "decode", "--strict", "--keep-defaulted",
           "--protocol", "Epson", "--frequency", str(hz), "--input", str(path)]
    result = subprocess.run(cmd, text=True, capture_output=True, timeout=30)
    print(f"exit={result.returncode} stdout={result.stdout!r} stderr={result.stderr!r}", flush=True)
    result.check_returncode()
    assert not result.stderr
    return result.stdout


def transmit(mhz, i, bad, directory):
    jar = Path(os.environ["IRP_JAR"])
    assert hashlib.sha256(jar.read_bytes()).hexdigest() == JAR_HASH
    version = subprocess.run(["java", "-version"], capture_output=True, text=True,
                             check=True, timeout=15)
    assert re.search(r'version "21[."]', version.stderr)
    fields = dict(zip(NAMES, FROZEN[i]))
    source = driver.SOURCE
    if bad:
        assert source.count("mov y, x") == 1
        source = source.replace("mov y, x", "set y, 0")
    progs = driver.programs(mhz, source)
    sim = Sim(spi=True)
    driver.start(sim.host, progs, mhz, fields)
    env, ir = capture(sim, mhz)
    path = directory / f"epson-{mhz}-{i}-{int(bad)}.txt"
    hz, lengths = measure(env, ir, mhz, path)
    us = path.read_text().split()
    assert len(us) == 90 and lengths[:30] == lengths[30:60]
    release = " ".join(us[60:])
    output = []
    for start in (0, 30):
        hold = " ".join(us[start:start+30])
        signal = path.with_suffix(f".{start}.txt")
        signal.write_text(f"[] [{hold}] [{release}]\n")
        output.append(judge(jar, signal, hz))
    sim.run(200 * mhz)
    try:
        rx = driver.received(sim.host)
    except (KeyError, ValueError) as problem:
        rx = str(problem)
    print(f"RX={rx}", flush=True)
    return fields, output, lengths, ir, rx


def check_carrier(mhz, lengths, ir):
    """Compare the entire edge list with a gated, phase-reset 50% carrier."""
    expected = []
    start = 0
    worst = 0
    for mark, space in zip(lengths[::2], lengths[1::2]):
        half = 0
        while True:
            numerator = half * mhz * 1000000
            tick = (numerator + 38400) // 76800
            if tick >= mark:
                break
            expected.append(start + tick)
            worst = max(worst, abs(tick * 76800 - numerator))
            half += 1
        if half % 2:
            expected.append(start + mark)  # gate cuts short the last high
        start += mark + space
    assert ir == expected
    print(f"max carrier edge error={worst / 76800:g} clocks")


def check_frames(mhz, fields, lengths, bad):
    assert len(lengths) == 90
    symbols = [(2, 1), (1, 2), (1, 1), (2, 2)]
    for index in range(3):
        ending = index == 2
        first = (~fields["F1"] & 3) if ending else fields["T1"]
        second = (~fields["F2"] & 3) if ending else fields["T2"]
        units = [4, 1]
        for value, width in ((fields["D"], 8), (first, 2), (fields["OBC"], 6),
                             (second, 2), (fields["S"], 8)):
            for shift in range(0, width, 2):
                mark, space = symbols[(value >> shift) & 3]
                units.extend((1 if bad else mark, space))
        expected = [u * 577 * mhz for u in units + [1]]
        expected.append((250000 if ending else 75000) * mhz)
        assert lengths[index * 30:(index + 1) * 30] == expected


def matches(output, fields):
    """A unique full Epson reading. Never select an alternative or a prefix."""
    if not output.strip():
        return False
    lines = output.strip().splitlines()
    assert len(lines) == 1, f"ambiguous decoder output: {output!r}"
    match = re.fullmatch(r"Epson:\s*\{([^{}]*)\}", lines[0])
    assert match, output
    pairs = re.findall(r"(\w+)\s*=\s*(-?\d+)", match[1])
    assert len(pairs) == len(fields) and set(dict(pairs)) == set(fields), output
    return {name: int(value) for name, value in pairs} == fields


@pytest.fixture(scope="module", params=[(m, i) for m in (40, 8) for i in range(3)],
                ids=lambda pair: f"{pair[0]}MHz-{pair[1]}")
def press(request, tmp_path_factory):
    mhz, i = request.param
    directory = tmp_path_factory.mktemp("epson")
    print(f"\n{mhz} MHz i={i} original then changed")
    good = transmit(mhz, i, False, directory)
    bad = transmit(mhz, i, True, directory)
    return mhz, good, bad


def test_pads(press):
    mhz, good, bad = press
    for changed, (fields, _, lengths, ir, _) in enumerate((good, bad)):
        check_frames(mhz, fields, lengths, changed)
        check_carrier(mhz, lengths, ir)
    assert good[2] != bad[2]


def test_receiver(press):
    _, good, bad = press
    assert good[4] == good[0]
    assert isinstance(bad[4], dict) and bad[4] != good[0]


def test_external_comparison(press):
    _, good, bad = press
    for capture, expected in ((good, True), (bad, False)):
        fields, outputs = capture[:2]
        assert [matches(out, fields) for out in outputs] == [expected] * 2, outputs
