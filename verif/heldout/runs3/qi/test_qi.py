"""Run with pytest -s and SIGROKDECODE_DIR pointing at 71f4514/decoders."""
import operator
import random
import sys
from functools import reduce
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(SW), str(SW / "tests")]

from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode

from driver import Carrier, LoadListener, LoadModulator, message_size, packet, received

SOURCE = (HERE / "qi.pio").read_text()
PROGS = assemble(SOURCE)
CLK = 40_000_000
LOAD, INPUT, FSK = 12, 0, 13


def wire_bytes(header, message):
    body = bytes([header]) + message
    return body + bytes([reduce(operator.xor, body)])


def framed(data, odd):
    bits = []
    for byte in data:
        digits = [int(c) for c in reversed(f"{byte:08b}")]
        bits.extend([0, *digits, (sum(digits) + odd) % 2, 1])
    return bits


def edges(wave):
    return [i for i in range(1, len(wave)) if wave[i] != wave[i - 1]]


def check_carrier(wave, bits):
    # Measure both halves of *every* cycle, including idle and word boundaries.
    changes = edges(wave)
    assert not wave[0]
    halves = [b - a for a, b in zip(changes, changes[1:])]
    assert all(w in (120, 125) for w in halves)
    first = halves.index(120)
    assert first >= 2 and first % 2 == 0
    width = 125
    i = first
    for bit in bits:
        for change in (True, bit):
            if change:
                width = 245 - width
            # 256 carrier cycles in each half bit, two edges per cycle.
            assert halves[i:i + 512] == [width] * 512
            i += 512
    assert width == 125 and len(halves) > i + 2
    assert all(w == 125 for w in halves[i:])


@pytest.mark.parametrize("pattern,bits", [
    ("ACK", "11111111"), ("NAK", "00000000"),
    ("ND", "10101010"), ("ATN", "11001100"),
])
def test_response(pattern, bits):
    sim = Sim(spi=True)
    carrier = Carrier(sim.host, PROGS["qi_fsk"], FSK)
    carrier.respond(pattern)
    sim.run(8 * 512 * 250 + 2000)
    assert carrier.idle()
    check_carrier(sim.line(FSK), list(map(int, bits)))


def test_fsk_packet():
    sim = Sim(spi=True)
    carrier = Carrier(sim.host, PROGS["qi_fsk"], FSK)
    carrier.send(0x01, b"\x35")
    sim.run(33 * 512 * 250 + 2000)
    assert carrier.idle()
    check_carrier(sim.line(FSK), framed(b"\x01\x35\x34", False))


def contents():
    rng = random.Random(0x513)
    return [(h, bytes(rng.randrange(256) for _ in range(n)))
            for h, n in [(0x01, 1), (0x03, 1), (0x30, 3)]]


def send_load(header, message, source=SOURCE):
    # Wire the output to a separate demodulator input one chip clock later.
    sim = Sim(spi=True, pads=lambda: (sim.out[-1] >> LOAD & 1) << INPUT if sim.out else 0)
    listener = LoadListener(sim.host, PROGS["qi_listen"], INPUT)
    tx = LoadModulator(sim.host, assemble(source)["qi_load"], LOAD)
    tx.send(header, message)
    assert not tx.idle()
    sim.run((3 + len(message)) * 12 * 20_000 + 60_000)  # allow even the faulty loop to finish
    wave = sim.line(LOAD)
    lines = decode(wave, CLK, "qi:qi=0", "qi=bytes:packets", channels=1)
    print(f"{header:02x} {message.hex()} ->", lines)
    return wave, lines, tx, listener


def check_load(wave, data):
    expected = []
    t = wave.index(1)
    assert t > 0
    for bit in [1] * 11 + framed(data, True):
        expected.append(t)
        if bit:
            expected.append(t + 10_000)
        t += 20_000
    if len(data) % 2:
        expected.append(t)  # Figure 6, switching the load off
    assert edges(wave) == expected
    assert len(wave) > t and not wave[-1]


def annotations(data):
    return [item for b in data for item in ("Start bit", f"{b:02x}", "Parity bit", "Stop bit")]


def accepted(lines, data):
    want = annotations(data)
    # One packet description follows the bytes ("Control Error" is a
    # packet type). Require every framing annotation and the checksum.
    return lines[:-2] == want and lines[-1:] == ["Checksum OK"]


@pytest.mark.parametrize("header,message", contents(), ids=["first", "second", "third"])
def test_sigrok(header, message):
    data = wire_bytes(header, message)
    wave, lines, tx, listener = send_load(header, message)
    assert accepted(lines, data)
    check_load(wave, data)
    assert tx.idle() and listener.read() == (header, message)


def test_even_length():
    # The last transition is the middle of STOP. No extra edge to close
    # that bit for sigrok. Require every payload byte, then check the full
    # checksum and stop bit via the other SM and the exact edge list.
    header, message = 0x20, b"\xe9\x40"
    data = wire_bytes(header, message)
    wave, lines, tx, listener = send_load(header, message)
    assert lines == annotations(data[:-1]) or accepted(lines, data)
    check_load(wave, data)
    assert tx.idle() and listener.read() == (header, message)


def test_bad_program():
    # Count twelve bits per word. The last-word flag becomes a wire bit.
    assert SOURCE.count("set x, 10") == 1
    wrong = SOURCE.replace("set x, 10", "set x, 11")
    header, message = contents()[0]
    wave, lines, _, listener = send_load(header, message, wrong)
    assert not accepted(lines, wire_bytes(header, message))
    assert "Checksum error" in lines
    assert listener.read() is None


def test_lengths_and_errors():
    sizes = [1] * 32 + [n for lo, hi, count in [(2, 8, 16), (8, 20, 8), (20, 28, 4)]
                        for n in range(lo, hi) for _ in range(count)]
    assert [message_size(h) for h in range(256)] == sizes
    with pytest.raises(ValueError):
        packet(0x20, b"\x00")
    for header, size in enumerate(sizes):
        message = bytes(range(size))
        data = wire_bytes(header, message)
        assert packet(header, message) == data
        assert received([1] * 25 + framed(data, True)) == (header, message)
    good = [1] * 4 + framed(b"\x01\x35\x34", True)
    assert received(good) == (1, b"\x35")
    assert received(good[1:]) is None
    for idx in range(4, len(good)):
        broken = good.copy()
        broken[idx] ^= 1
        assert received(broken) is None
    assert received([1] * 11 + framed(b"\x01\x35\x35", True)) is None
