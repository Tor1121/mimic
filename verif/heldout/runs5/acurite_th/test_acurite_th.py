"""Offline pytest cases. Also executable directly with plain Python."""

import hashlib
from itertools import groupby
from time import perf_counter

from mimic.sim import Sim
from driver import DRAIN, RX_HZ, TX_HZ, arm, receive, send

SEEDS = (26, 11, 10)
MESSAGES = ("1a2f853604", "0b2f8536f5", "0a2f8536f4")


def reading(sensor, status=2, temp=-123, rh=54):
    return dict(model="Acurite-609TXC", id=sensor, battery_ok=int(status < 8),
                status=status, temperature_C=temp / 10, humidity=rh, mic="CHECKSUM")


def test_seeds():
    ids = []
    for i in range(3):
        digest = hashlib.sha256(f"5:acurite_th:{i}".encode()).digest()
        ids.append(1 + int.from_bytes(digest, "big") % 63)
    assert tuple(ids) == SEEDS


def inspect_send(sim):
    """Independent pin checks and message comparison, identical for controls."""
    assert TX_HZ == 20_000
    size = len(sim.out)
    assert len(sim.oe) == len(sim.pc) == len(sim.inp) == size
    assert not any(sim.inp)
    assert sim.oe == [0] * 224 + [1] * (size - 224)
    assert sim.out == sim.line(0)
    runs = [(level, len(list(group)) * 50) for level, group in groupby(sim.line(0))]
    assert runs.pop(0) == (0, 12000)
    assert len(runs) == 82
    assert runs[::2] == [(1, 500)] * 41
    assert runs[-1] == (0, 50000)
    gaps = runs[1:-1:2]
    assert all(level == 0 and us in (1000, 2000) for level, us in gaps)
    bits = "".join("1" if us == 2000 else "0" for _, us in gaps)
    data = int(bits, 2).to_bytes(5, "big")
    a, b, c, rh, check = data
    total = a + b + c + rh
    temp = ((b & 15) << 8) + c
    if temp >= 2048:
        temp -= 4096
    result = []
    if total and total % 256 == check and rh <= 100:
        result.append(reading(a, b >> 4, temp, rh))
    return data, result


def test_transmit():
    for sensor, expected in zip(SEEDS, MESSAGES):
        for wrong in (False, True):
            sim = send(sensor, wrong)
            data, result = inspect_send(sim)
            print("TX", sensor, wrong, len(sim.out), data.hex(), result)
            reference = bytes.fromhex(expected)
            assert data[:4] == reference[:4]
            assert data[4] == (reference[4] ^ (255 if wrong else 0))
            assert result == ([] if wrong else [reading(sensor)])


def bits_of(message):
    return "".join(f"{byte:08b}" for byte in bytes.fromhex(message))


def waveform(bits, idle=2000, jitter=False):
    """Our synthetic sensor. Widths in RX clocks. End with a closing mark."""
    assert RX_HZ == 40_000
    signal = []
    for i, bit in enumerate(bits):
        adjust = (i * 7 % 17 - 8) if jitter else 0
        signal += [1] * (20 - adjust // 2)
        signal += [0] * ((80 if bit == "1" else 40) + adjust)
    return signal + [1] * 20 + [0] * idle


def listen(signal, wrong=False):
    source = iter(())
    sim = Sim(pads=lambda: next(source, 0), store=True)
    arm(sim, wrong)
    setup = len(sim.oe)
    assert setup == 412
    source = iter(signal)
    result = receive(sim, len(signal))
    assert len(sim.oe) == setup + len(signal) + DRAIN
    assert not any(sim.oe) and not any(sim.out)
    print("RX", wrong, len(signal), len(sim.oe), result)
    return result


def test_receive():
    for sensor, message in zip(SEEDS, MESSAGES):
        signal = waveform(bits_of(message))
        assert listen(signal) == [reading(sensor)]
        assert listen(signal, True) == [dict(reading(sensor), battery_ok=0)]


def encode(sensor, status, temp, rh):
    payload = (sensor << 24) | (status << 20) | ((temp & 4095) << 8) | rh
    return bits_of(f"{payload:08x}{sum(payload.to_bytes(4, 'big')) % 256:02x}")


def test_rows_and_limits():
    # A nonzero full sum of 256 is valid even though the check byte is zero.
    cases = [(255, 0, 1, 0), (255, 0, 1, 0), (0, 8, -2048, 100),
             (128, 7, 2047, 1), (255, 15, -1, 100)]
    signal = [0] * 137
    for index, fields in enumerate(cases):
        signal += waveform(encode(*fields), idle=160 if index < 4 else 0, jitter=True)
    assert listen(signal) == [reading(*fields) for fields in cases]


def test_rejections_then_recovery():
    good = bits_of(MESSAGES[0])
    invalid = ["0" * 40, encode(1, 3, 200, 101), good[:-1] + "1",
               good[:17], good[:32], good[:-1], good + "0", good * 2]
    signal = []
    for row in invalid + [bits_of(MESSAGES[1])]:
        signal += waveform(row, idle=160)
    assert listen(signal) == [reading(11)]


if __name__ == "__main__":
    start = perf_counter()
    for test in (test_seeds, test_transmit, test_receive, test_rows_and_limits,
                 test_rejections_then_recovery):
        test()
        print(test.__name__, "PASS")
    print(f"Elapsed {perf_counter() - start:.3f} s")
