"""Standalone pytest functions. All RX stimuli originate in this file."""
from hashlib import sha256
from itertools import groupby
from random import Random

from mimic.sim import Sim

import driver


IDS = (20, 1, 25)
FRAMES = ("014514246536d8", "01450124653615", "0145192465365b")
TX_SETUP = 377
TX_LEAD = 294
RX_SETUP = 488


def bits(data):
    return [int(bit) for byte in data for bit in f"{byte:08b}"]


def digest(body):
    assert len(body) == 5
    acc, key = 0, 0x3E
    for bit in bits(body):
        if bit:
            acc ^= key
        key = (key >> 1) ^ (0x98 if key & 1 else 0)
    return acc ^ 0x64


def frame(ident, channel=3, low=0, raw=1125, rh=54, prefix=1, kind=0x45):
    flags = low << 7 | (channel - 1) << 4 | raw >> 8
    body = bytes((kind, ident, flags, raw & 255, rh))
    return bytes([prefix]) + body + bytes([digest(body)])


def reading(ident, channel=3, ok=1, temp=72.5, rh=54):
    return dict(model="Ambientweather-F007TH", id=ident, channel=channel,
                battery_ok=ok, temperature_F=temp, humidity=rh, mic="CRC")


def test_pio_controls():
    for tx, target in ((True, "compose"), (False, "fields")):
        normal = driver._programs(tx, False)
        faulty = driver._programs(tx, True)
        differences = []
        for name, program in normal.items():
            words = program.instructions
            other = faulty[name].instructions
            assert len(words) == len(other) <= 32
            for pc, (a, b) in enumerate(zip(words, other)):
                if a != b:
                    differences.append((name, pc, hex(a), hex(b)))
        print("Mutation", differences)
        assert len(differences) == 1 and differences[0][0] == target


def test_seeds():
    chosen = []
    for i in range(3):
        seed = f"5:ambient_weather:{i}".encode()
        ident = 1 + int.from_bytes(sha256(seed).digest(), "big") % 63
        if ident not in chosen:
            chosen.append(ident)
    assert tuple(chosen) == IDS
    assert tuple(frame(i).hex() for i in chosen) == FRAMES


def manchester(data, half):
    return [level for bit in data for level in (bit, 1 - bit)
            for _ in range(half)]


def inspect_tx(sim):
    """Check setup, drive, framing, timing and digest before comparing fields."""
    half = driver.TX_HZ // 2000
    start = TX_SETUP + TX_LEAD
    end = start + 3 * 56 * 2 * half
    assert driver.TX_HZ == 8000
    assert len(sim.out) == end + driver.TX_HZ // 20
    assert sim.inp == [0] * len(sim.out)
    assert sim.oe == [0] * TX_SETUP + [1] * (len(sim.out) - TX_SETUP)
    wire = sim.line(0)
    assert wire == sim.out
    assert not any(wire[:start] + wire[end:])
    runs = [(v, len(list(g))) for v, g in groupby(wire)]
    assert runs[0] == (0, start + half)
    assert runs[-1][0] == 0
    pairs = (len(runs) - 1) // 2
    assert 1 <= pairs <= 1200
    assert all(1 <= n * 125 <= 100000 for v, n in runs[1:])
    data = []
    for pos in range(start, end, 2 * half):
        value = wire[pos]
        assert wire[pos:pos + half] == [value] * half
        assert wire[pos + half:pos + 2 * half] == [1 - value] * half
        data.append(value)
    packet = int("".join(map(str, data[:56])), 2).to_bytes(7, "big")
    assert wire == [0] * start + manchester(bits(packet) * 3, half) + [0] * 400
    assert packet[:2] == b"\x01\x45"
    assert digest(packet[1:6]) == packet[6]
    _, _, ident, flags, lo, rh, _ = packet
    raw = (flags & 15) * 256 + lo
    assert raw < 3840 and rh <= 100
    result = reading(ident, 1 + ((flags >> 4) & 7), 1 - (flags >> 7),
                     (raw - 400) / 10, rh)
    print("TX", packet.hex(), pairs, "pairs", runs[-1][1] * 125, "us low", result)
    return [result]


def test_send():
    for ident in IDS:
        for wrong in (False, True):
            actual = inspect_tx(driver.send(ident, wrong))
            assert (actual == [reading(ident)]) == (not wrong)
            if wrong:
                assert actual == [reading(ident, ok=0)]


def recording(data, *, scale=1, jitter=0, seed=0, gap=4000):
    # Trim the first (idle) half. Vary actual edges independently, without
    # disturbing the average clock or inserting extra transitions.
    nominal = manchester(data, driver.RX_HZ // 2000)
    nominal = nominal[nominal.index(1):]
    rng = Random(seed)
    samples = []
    elapsed = 0
    for level, group in groupby(nominal):
        elapsed += len(list(group))
        stop = round(elapsed * scale) + rng.randint(-jitter, jitter)
        samples.extend([level] * (stop - len(samples)))
    return samples + [0] * gap


def replay(samples, wrong=False):
    source = iter(())
    sim = Sim(pads=lambda: next(source, 0), store=True)
    driver.arm(sim, wrong)
    assert len(sim.out) == RX_SETUP and not any(sim.inp)
    source = iter(samples)
    result = driver.receive(sim, len(samples))
    assert len(sim.out) == RX_SETUP + len(samples) + driver.DRAIN
    assert sim.inp[RX_SETUP:] == samples + [0] * driver.DRAIN
    assert not any(sim.oe)
    print("RX", len(samples), "clocks", wrong, result)
    return result


def test_receive():
    for ident in IDS:
        samples = recording(bits(frame(ident)) * 3)
        for wrong in (False, True):
            actual = replay(samples, wrong)
            assert (actual == [reading(ident)]) == (not wrong)
            if wrong:
                assert len(actual) == 1 and actual[0]["battery_ok"] == 0


def test_search_limits_and_order():
    # Separate valid bursts. The first two begin off byte boundaries.
    first = frame(205, 8, 1, 0, 100, prefix=0xFD)
    second = frame(0, 1, 0, 3839, 0)
    a = recording([0, 1, 0] + bits(first + second), scale=0.92, jitter=4, seed=1)
    b = recording([0] * 9 + bits(second), scale=1.08, jitter=4, seed=2)
    c = recording(bits(frame(255, 5, 1, 347, 31)), gap=0)
    assert replay(a + b + c) == [reading(205, 8, 0, -40, 100),
                                 reading(0, 1, 1, 343.9, 0),
                                 reading(255, 5, 0, -5.3, 31)]


def test_rejections_and_recovery():
    damaged = bytearray(frame(202))
    damaged[2] ^= 4
    bad = (frame(9, raw=3840) + frame(77, rh=101) + frame(3, prefix=2)
           + frame(44, kind=0x55) + damaged)
    assert replay(recording(bits(bad))) == []
    partial = bits(frame(65))[:-1]
    samples = recording(partial) + recording(bits(damaged + frame(66) + frame(67)))
    assert replay(samples) == [reading(66)]


def test_reset_limit():
    # Low ending in a half-bit (ID 1) or beginning after a high half
    # (ID 20). Check both sides of 2400 us, allowing clock granularity.
    for ident in (1, 20):
        data = bits(frame(ident))
        for low_clocks, count in ((188, 1), (196, 2)):
            gap = low_clocks - 40 * data[-1]
            samples = recording(data, gap=gap) + recording(data, gap=0)
            assert replay(samples) == [reading(ident)] * count


if __name__ == "__main__":
    test_pio_controls()
    test_seeds()
    test_send()
    test_receive()
    test_search_limits_and_order()
    test_rejections_and_recovery()
    test_reset_limit()
    print("All checks passed")
