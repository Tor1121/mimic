"""Run from the repository root with PYTHONPATH=sw and IRP_JAR set."""
import hashlib
import itertools
import os
from pathlib import Path
import re
import subprocess

import pytest

from mimic import regs
from mimic.asm import assemble
from mimic.sim import Sim
from .driver import CARRIER, DONE, ENVELOPE, press_word, read_frame, setup_rx, setup_tx

CLOCK = 40_000_000
JAR_HASH = "bd65fa947bf0698fc0c9eed50ad8ed2e300fae8c8bbbf33e71219956fb2b494e"
# Counter i, D, F. Frozen before the first decode.
CASES = [(0, 235, 32), (1, 207, 251), (2, 236, 90)]


def test_draw():
    seen = set()
    for i, d, f in CASES:
        drawn = tuple(int.from_bytes(hashlib.sha256(
            f"round4:Xiaomi:{i}:{p}".encode()).digest(), "big") % 256 for p in ("D", "F"))
        assert drawn == (d, f) and drawn not in seen
        seen.add(drawn)


def programs(swapped):
    source = Path(__file__).with_name("xiaomi.pio").read_text()
    if swapped:
        # Same FIFO word. Exchange D and F in PIO before saving the frame.
        # XOR and the sum of the dibits are invariant under this fault.
        original = "mov isr, osr        side 0"
        assert source.count(original) == 1
        source = source.replace(original, """out x, 8 side 0
    out y, 8 side 0
    in y, 8 side 0
    in x, 8 side 0
    out x, 16 side 0
    in x, 16 side 0""")
    result = assemble(source)
    assert len(result["xiaomi_tx"].instructions) == (32 if swapped else 27)
    return result


def transmit(d, f, swapped):
    code = programs(swapped)
    sim = Sim(spi=True)
    setup_tx(sim.host, code, CLOCK)
    setup_rx(sim.host, code, CLOCK)
    sim.bus.write(regs.SYSCFG, 1)  # internal pad loopback for SM2
    sim.host.put(0, press_word(d, f))
    sim.host.enable_in_sync(0b111)
    sim.run(61 * (CLOCK // 1000))  # includes idle beyond release
    envelope, carrier, done = (bytearray(sim.wave(pin)) for pin in (ENVELOPE, CARRIER, DONE))
    start, stop = envelope.index(1), done.index(1)
    assert not any(envelope[stop:]) and all(done[stop:])
    assert not any(carrier[:start]) and not any(carrier[stop:])
    assert sim.host.tx_empty(0)
    received = [read_frame(sim.host) for _ in range(sim.host.rx_level(2))]
    return envelope[start:stop], carrier[start:stop], received


def lengths(wave):
    return [sum(1 for _ in run) for _, run in itertools.groupby(wave)]


def inspect_envelope(runs, d, f):
    assert len(runs) == 48
    for frame in (runs[:24], runs[24:]):
        assert sum(frame) == CLOCK * 30 // 1000
        assert frame[0] == CLOCK // 1000
        unit = CLOCK * 290 // 1_000_000
        assert frame[1] == 2 * unit
        assert frame[2::2] == [2 * unit] * 11
        bits = ""
        for space in frame[3:-1:2]:
            digit, remainder = divmod(space, unit)
            assert not remainder and 2 <= digit <= 5
            bits += format(digit - 2, "02b")
        assert bits[:16] == f"{d:08b}{f:08b}"
        nibbles = [int(bits[i:i+4], 2) for i in range(0, 20, 4)]
        a, b, c, e, check = nibbles
        assert check == a ^ b ^ c ^ e


def inspect_carrier(runs, wave):
    pos = 0
    periods, widths, delays, ends = [], [], [], []
    for mark, gap in zip(runs[::2], runs[1::2]):
        burst = wave[pos:pos+mark]
        assert not any(wave[pos+mark:pos+mark+gap])
        pos += mark + gap
        assert burst[0] == burst[-1] == 0
        edges = lengths(burst)
        assert len(edges) == 2 * ((mark * 36_000 + CLOCK // 2) // CLOCK) + 1
        delays.append(edges[0])
        ends.append(edges[-1])
        widths.extend(edges[1::2])
        periods.extend(a + b for a, b in zip(edges[1:-2:2], edges[2:-1:2]))
    assert pos == len(wave)
    assert 35 <= min(delays) <= max(delays) <= 70
    assert len(widths) == 534 and len(periods) == 510
    assert set(widths) <= {381, 382}
    assert set(periods) <= {1111, 1112}
    hz = (CLOCK * len(periods) + sum(periods) // 2) // sum(periods)
    print("carrier", len(widths), "pulses", len(periods), "periods in", sum(periods),
          "clocks", hz, "Hz, onset", min(delays), max(delays), "widths", set(widths),
          "periods", set(periods), "last low", min(ends), max(ends))
    assert abs(hz - 36_000) <= 3
    return hz


def decode(path, runs, hz):
    jar = Path(os.environ["IRP_JAR"])
    assert hashlib.sha256(jar.read_bytes()).hexdigest() == JAR_HASH
    version = subprocess.run(["java", "-version"], text=True, capture_output=True,
                             check=True, timeout=15)
    assert 'version "21.' in version.stderr
    us = [(n * 1_000_000 + CLOCK // 2) // CLOCK for n in runs]
    assert min(us) > 0
    path.write_text(" ".join(map(str, us)) + "\n", encoding="ascii")
    assert len(runs) == 48 and runs[:24] == runs[24:]
    outputs = []
    for start in (0, 24):
        signal = path.with_suffix(f".{start}.txt")
        frame = " ".join(map(str, us[start:start+24]))
        signal.write_text(f"[] [{frame}]\n", encoding="ascii")
        outputs.append(judge(jar, signal, hz))
    return outputs


def judge(jar, path, hz):
    result = subprocess.run(["java", "-jar", str(jar), "decode", "--strict",
                             "--keep-defaulted", "--protocol", "Xiaomi", "--frequency",
                             str(hz), "--input", str(path)], text=True, capture_output=True,
                            check=True, timeout=60)
    print(path.name, path.read_text(), "stdout", repr(result.stdout), "stderr", repr(result.stderr))
    assert not result.stderr, result.stderr
    return result.stdout


def readings(output):
    """Keep every named result. Never pick a matching alternative from a list."""
    results = []
    for line in output.splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"\s*Xiaomi:\s*\{([^{}]*)\}\s*", line)
        assert match, f"unexpected or ambiguous judge output: {output!r}"
        fields = re.findall(r"\b([DF])\s*=\s*(\d+)\b", match[1])
        assert sorted(key for key, value in fields) == ["D", "F"], output
        values = dict(fields)
        results.append((int(values["D"]), int(values["F"])))
    return results


@pytest.fixture(scope="module", params=CASES, ids=["i0", "i1", "i2"])
def captures(request, tmp_path_factory):
    i, d, f = request.param
    directory = tmp_path_factory.mktemp(f"xiaomi-{i}")
    presses = []
    for label, swapped in (("good", False), ("bad", True)):
        envelope, carrier, rx = transmit(d, f, swapped)
        runs = lengths(envelope)
        print(i, label, "receiver", rx, flush=True)
        hz = inspect_carrier(runs, carrier)
        output = decode(directory / f"{i}-{label}.txt", runs, hz)
        presses.append((runs, rx, output))
    return (d, f), presses


def test_pads(captures):
    sent, (good, bad) = captures
    inspect_envelope(good[0], *sent)
    inspect_envelope(bad[0], *sent[::-1])


def test_receiver(captures):
    sent, (good, bad) = captures
    assert good[1] == [sent] * 2
    assert bad[1] == [sent[::-1]] * 2


def test_strict_comparison(captures):
    sent, (good, bad) = captures
    # Strict mode judges the whole signal. Check each constituent frame too.
    inspect_envelope(good[0], *sent)
    inspect_envelope(bad[0], *sent[::-1])
    assert [readings(out) for out in good[2]] == [[sent]] * 2
    assert [readings(out) for out in bad[2]] == [[sent[::-1]]] * 2
