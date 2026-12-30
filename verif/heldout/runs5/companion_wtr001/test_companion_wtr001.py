"""Pytest tests. The same functions also run directly without pytest."""
import hashlib
import itertools
import time

import driver
from mimic.sim import Sim

SEEDS = (26, 17, 8)
ROWS = ("01010000110010", "01010011010101", "01010011100000")
WIDTHS = {"s": (1464, 1464), "0": (732, 2196), "1": (2196, 732)}


def reading(value):
    return {"model": "Companion-WTR001", "temperature_C": float(value), "mic": "PARITY"}


def test_seed_inputs():
    found = []
    for i in itertools.count():
        digest = hashlib.sha256(f"5:companion_wtr001:{i}".encode()).digest()
        value = int.from_bytes(digest, "big") % 31 + 5
        if value not in found:
            found.append(value)
        if len(found) == 3:
            break
    assert tuple(found) == SEEDS


def tx_result(sim, expected):
    """Validate the full physical profile before extracting any reading."""
    assert driver.TX_HZ == 250000
    assert len(sim.out) == len(sim.oe) == len(sim.inp) == len(sim.pc) == 68342
    assert not any(sim.inp)
    assert sim.oe == [0] * 210 + [1] * (68342 - 210)
    assert sim.out == sim.line(0)
    runs = [(level, sum(1 for _ in g)) for level, g in itertools.groupby(sim.line(0))]
    assert runs.pop(0) == (0, 576)
    assert len(runs) == 2 * 76
    symbols = ""
    for index, ((hi, high), (lo, low)) in enumerate(zip(runs[::2], runs[1::2])):
        assert (hi, lo) == (1, 0)
        pair = high * 4, low * 4
        if index == 75:
            assert pair == (1464, 50000)
            symbols += "s"
        else:
            symbols += {widths: k for k, widths in WIDTHS.items()}[pair]
    assert symbols[::15] == "s" * 6
    rows = [symbols[i:i + 14] for i in range(1, 76, 15)]
    assert len(set(rows)) == 1
    bits = rows[0]
    assert bits[:13] == expected[:13]
    assert bits[5] == "0"
    digit = int(bits[0:5][::-1], 2)
    whole = int("".join(bits[i] for i in [12, 7, 6, 11, 10, 9, 8]), 2)
    assert 10 <= digit <= 19 and 11 <= whole <= 111
    if bits.count("1") % 2 == 0:
        return bits, []
    return bits, [reading((10 * (whole - 41) + digit - 10) / 10)]


def test_send():
    for wrong in (False, True):
        for value, row in zip(SEEDS, ROWS):
            sim = driver.send(value, wrong)
            bits, result = tx_result(sim, row)
            print("TX", value, wrong, bits, result)
            assert (result == [reading(value)]) == (not wrong)
            assert bits == (row[:-1] + str(1 - int(row[-1])) if wrong else row)


def burst(rows, jitter=0, idle=50000):
    """Our own stimulus. Round cumulative edges to RX clocks."""
    symbols = "s" + "".join(row + "s" for row in rows)
    wave = bytearray()
    us = 0
    for i, symbol in enumerate(symbols):
        hi, lo = WIDTHS[symbol]
        delta = jitter * ((i % 3) - 1)
        for state, duration in ((1, hi + delta), (0, idle if i == len(symbols)-1 else lo - delta)):
            us += duration
            end = (us * driver.RX_HZ + 500000) // 1000000
            wave.extend(bytes([state]) * (end - len(wave)))
    return wave


def listen(wave, wrong=False):
    samples = iter(())
    sim = Sim(pads=lambda: next(samples, 0))
    driver.arm(sim, wrong)
    start = len(sim.oe)
    samples = iter(wave)
    answer = driver.receive(sim, len(wave))
    assert start == 790
    assert len(sim.oe) == start + len(wave) + driver.DRAIN
    assert not any(sim.oe) and not any(sim.out)
    return answer


def test_receive():
    for wrong in (False, True):
        for value, row in zip(SEEDS, ROWS):
            wave = burst([row] * 5)
            result = listen(wave, wrong)
            print("RX", value, wrong, len(wave), result)
            assert (result == [reading(value)]) == (not wrong)
            assert result == [reading(value + int(wrong))]


def encode(whole, digit, fixed="0"):
    payload = f"{digit:05b}"[::-1] + fixed
    payload += "".join(str(whole >> j & 1) for j in (4, 5, 0, 1, 2, 3, 6))
    return payload + str(1 - payload.count("1") % 2)


def test_vote_and_rearm():
    a, b, c = ROWS
    wave = (burst([a, b, c, c, c], 180) + burst([a, c, b, c, c], 120)
            + burst([b, a, b, c, b], 160))
    assert listen(wave) == [reading(8), reading(8), reading(17)]


def test_limits_and_fraction():
    wave = b"".join(burst([encode(whole, d)] * 3, idle=10000)
                    for whole, d in [(11, 10), (40, 19), (41, 15), (111, 19)])
    assert listen(wave) == [reading(t) for t in (-30, -0.1, 0.5, 70.9)]


def test_gaps_and_drain():
    row = ROWS[0]
    # Stretch the low in the middle of each of three rows past the
    # gap limit. No complete rows remain. Splitting votes across a
    # reset must not produce a reading either.
    wave = burst([row] * 3)
    for i in (38, 23, 8):
        offset = round(i * 2928 * driver.RX_HZ / 1000000)
        wave[offset:offset] = bytes(230)
    assert listen(wave) == []
    assert listen(burst([row] * 2, idle=8400) + burst([row])) == []
    assert listen(burst([row] * 2, idle=7600) + burst([row], idle=0)) == [reading(26)]


def test_rejection():
    a, b, c = ROWS
    invalid = [a[:-1] + "1", a[:-1], a + "0", encode(42, 10, "1"),
               encode(11, 9), encode(111, 20), encode(10, 10), encode(112, 10)]
    wave = burst([a, b, a, b, c]) + burst([a, a])
    wave += b"".join(burst([row] * 3, idle=10000) for row in invalid)
    assert listen(wave) == []


if __name__ == "__main__":
    start_time = time.monotonic()
    for test in (test_seed_inputs, test_send, test_receive, test_vote_and_rearm,
                 test_limits_and_fraction, test_gaps_and_drain, test_rejection):
        test()
        print(test.__name__, "passed", flush=True)
    print(f"elapsed {time.monotonic() - start_time:.2f} s")
