"""Run with pytest and the pinned SIGROKDECODE_DIR (see REPORT.md)."""
import random
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(HERE), str(SW), str(SW / "tests")]

from driver import Receiver, Transmitter
from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode

SOURCE = (HERE / "sae_j1850_vpw.pio").read_text()
PROGRAMS = assemble(SOURCE)
CLOCK = 40_000_000
PIN = 14


def messages():
    rng = random.Random(0x1850)
    for header, size in [(b'\x55', 4), (b'\x6c\x55\x01', 1), (b'\x6c\x01\x55', 8)]:
        yield header, bytes(rng.randrange(256) for _ in range(size))


def remainder(data):
    """MSB-first polynomial long division, independent of the chip's CRC unit."""
    r = 0xff
    for byte in data:
        r ^= byte
        for _ in range(8):
            r <<= 1
            if r & 0x100:
                r ^= 0x11d
    return r


def checked(body):
    frame = body + bytes([remainder(body) ^ 0xff])
    assert remainder(frame) == 0xc4  # AN1731 p. 9
    return frame


def durations(frame):
    """Nominal microseconds at 1x, SOF followed by the pulses of Fig. 2."""
    yield 200
    for byte in frame:
        for shift in range(7, -1, -1):
            bit = byte >> shift & 1
            passive = shift % 2
            yield 128 if bit == passive else 64


def check_timing(wave, frames, speed):
    scale = 40 // speed
    edges = iter(i for i in range(1, len(wave)) if wave[i] != wave[i - 1])
    end = 0
    assert wave[0] == 0
    for frame in frames:
        start = next(edges)
        assert start - end >= 300 * scale
        for width in durations(frame):
            end = next(edges)
            assert end - start == width * scale
            start = end
    assert next(edges, None) is None and len(wave) - end >= 300 * scale


def judge(wave):
    lines = decode(wave, CLOCK, "sae_j1850_vpw:data=0", "sae_j1850_vpw=sof:byte:ifs:warn")
    print("sigrok", " ".join(lines))
    return lines


def expected(frame, speed):
    return [f"{speed}x SOF", *frame.hex(" ").split(), "EOF"]


def transmit(prog, cases, speed):
    # Sense our own transmission through the transceiver. No external driver.
    sim = Sim(spi=True, pads=lambda: sim.out[-1] if sim.out else 0)
    tx = Transmitter(sim.host, prog, speed=speed)
    for header, data in cases:
        tx.send(header, data)
        # Allow for idle, SOF, the worst-case bit lengths, CRC and IFS.
        sim.run((900 + 128 * 8 * (len(header) + len(data) + 1)) * (40 // speed))
        assert tx.result() is True
    return sim.wave(PIN)


def receive(wave, speed):
    samples = iter(())
    sim = Sim(pads=lambda: next(samples, 0) << PIN)
    rx = Receiver(sim.host, PROGRAMS["vpw_rx"], speed=speed)
    samples = iter(wave)
    frames = []
    # Poll at intervals shorter than four bytes even with all short pulses.
    interval = 56_000 // speed
    for start in range(0, len(wave), interval):
        sim.run(min(interval, len(wave) - start))
        frames.extend(rx.poll())
    return frames


@pytest.mark.parametrize("speed", [1, 4])
def test_frames(speed):
    cases = list(messages())
    frames = [checked(h + d) for h, d in cases]
    wave = transmit(PROGRAMS["vpw_tx"], cases, speed)
    assert judge(wave) == [line for frame in frames for line in expected(frame, speed)]
    check_timing(wave, frames, speed)
    assert receive(wave, speed) == [(h + d, True) for h, d in cases]


def test_wrong_program():
    # Reverse just the passive pulse decision. CRC computation still sees
    # the original bits. The wire still carries a complete, decodable frame.
    wrong = SOURCE.replace("jmp !y active", "jmp y-- active")
    header, data = next(messages())
    frame = checked(header + data)
    wave = transmit(assemble(wrong)["vpw_tx"], [(header, data)], 4)
    lines = judge(wave)
    assert lines != expected(frame, 4)
    corrupted = bytes(b ^ 0xaa for b in frame)
    assert lines == expected(corrupted, 4)
    assert receive(wave, 4) == [(corrupted[:-1], False)]


@pytest.mark.parametrize("header, dominant_at", [(0xd5, 264), (0x55, 328)])
def test_lose_arbitration_and_retry(header, dominant_at):
    # Another sender wins with a zero on the first (passive) or second
    # (active) bit. Both divergences last 64 us in 1x units.
    scale = 40 // 4
    sof = None

    def bus():
        nonlocal sof
        now = len(sim.out)
        driven = sim.out[-1] if now else 0
        if now < 4000:  # bus initially occupied
            return 1 << PIN
        if driven and sof is None:
            sof = now - 1
        if sof is not None and dominant_at * scale <= now - sof < (dominant_at + 64) * scale:
            return 1 << PIN
        return driven

    sim = Sim(pads=bus)
    tx = Transmitter(sim.host, PROGRAMS["vpw_tx"], speed=4)
    args = bytes([header]), b'\x00\xff\x55\xaa'
    tx.send(*args)
    sim.run(16_000)
    assert sof >= 4000 + 300 * scale
    assert tx.result() is False
    assert not any(sim.wave(PIN)[sof + dominant_at * scale:])
    retry = len(sim.out)
    tx.send(*args)
    sim.run(75_000)
    assert tx.result() is True
    check_timing(sim.wave(PIN)[retry:], [checked(b''.join(args))], 4)


def test_answer_in_a_new_frame():
    # A peer at 4x uses alternating extremes of the Table 3 TX ranges.
    request = bytes.fromhex("6c 55 01 11")
    limits = {200: (182, 218), 64: (49, 79), 128: (112, 145)}
    pulses = [0] * 3200
    for i, nominal in enumerate(durations(checked(request))):
        width = limits[nominal][(i // 2) % 2]
        pulses.extend([1 - i % 2] * (width * 10))
    peer = iter(())
    sim = Sim(pads=lambda: (next(peer, 0) << PIN) | (sim.out[-1] if sim.out else 0))
    rx = Receiver(sim.host, PROGRAMS["vpw_rx"], speed=4)
    peer = iter(pulses)
    sim.run(len(pulses) + 3200)
    [(body, good)] = rx.poll()
    assert good and body == request
    # Host echo policy for this test. Reuse SM0 after the incoming frame.
    tx = Transmitter(sim.host, PROGRAMS["vpw_tx"], speed=4)
    header = bytes([body[0], body[2], body[1]])
    tx.send(header, body[3:])
    sim.run(65_000)
    assert tx.result() is True
    assert judge(sim.wave(PIN)) == expected(checked(header + body[3:]), 4)
