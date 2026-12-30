"""Pytest tests, also runnable with plain Python. All stimulus is local."""
from functools import reduce
from hashlib import sha256
from itertools import groupby
from operator import xor
from time import perf_counter

from mimic.asm import assemble
from mimic.sim import Sim

import driver

IDS = (38, 24, 57)
PACKETS = ("fa2611155b8f26002a", "fa1811155b8f260014", "fa3911155b8f260035")
SECONDS = (180, 0, 0, 0, 0, 0, 0, 5, 30, 30, 30, 30, 30, 30, 30, 5)


def _expected(ident, depth=347, temp=223, flags=5, code=8):
    return {"model": "TS-FT002", "id": ident, "depth_cm": depth,
            "temperature_C": temp / 10, "flags": flags,
            "interval_s": SECONDS[code], "mic": "CHECKSUM"}


def _packet(ident, depth=347, temp=223, flags=5, code=8, unused=0,
            sync=250, kind=17):
    raw = temp + 400
    data = bytes([sync, ident, kind, depth // 16, 16*flags + depth % 16,
                  16*code + raw % 16, raw // 16, unused])
    return data + bytes([reduce(xor, data, 0)])


def _bits(packet):
    return [int(b) for byte in packet for b in f"{byte:08b}"[::-1]]


def test_inputs():
    assert driver.TX_HZ == driver.RX_HZ == 250_000
    seeds = [int(sha256(f"5:ts_ft002:{i}".encode()).hexdigest(), 16) % 63 + 1
             for i in range(3)]
    assert tuple(seeds) == IDS
    assert tuple(_packet(n).hex() for n in seeds) == PACKETS
    print("PIO sizes", {k: len(p.instructions)
                        for k, p in assemble(driver._SOURCE).items()})


def _measure(sim):
    """Check every output clock, then measure durations independently."""
    line = sim.line(0)
    assert len(line) == len(sim.oe) == len(sim.inp) == len(sim.out)
    assert not any(sim.inp)
    assert sim.out == line  # no drive on other outputs, no hidden highs
    first = line.index(1)
    drive = sim.oe.index(1)
    assert 0 < drive < first
    assert sim.oe == [0]*drive + [1]*(len(line)-drive)
    runs = [(level, len(list(samples))) for level, samples in groupby(line)]
    assert runs[0] == (0, first) and len(runs) == 293
    edges = [first]
    for _, count in runs[1:]:
        edges.append(edges[-1] + count)
    assert edges[-1] == len(line)
    times = [round(t * 1_000_000 / driver.TX_HZ) for t in edges]
    widths = [b-a for a, b in zip(times, times[1:])]
    assert all(1 <= w <= 100_000 for w in widths)
    assert widths[::2] == [500]*146
    lows = widths[1::2]
    assert lows[72] == 1876 and lows[-1] == 50000
    rows = []
    for gaps in (lows[:72], lows[73:-1]):
        assert len(gaps) == 72 and set(gaps) <= {464, 948}
        bits = [int(g == 948) for g in gaps]
        rows.append(bytes(sum(bits[i+j] << j for j in range(8))
                          for i in range(0, 72, 8)))
    assert rows[0] == rows[1]
    print("TX", len(line), "OE", drive, "first", first, "rows",
          *(row.hex() for row in rows))
    return rows


def _decode(rows):
    """Local first-row comparison, including the XOR of byte 7."""
    b = rows[0]
    if b[0] != 0xFA or b[2] != 0x11 or reduce(xor, b, 0):
        return []
    return [_expected(b[1], (b[3] << 4) | (b[4] & 15),
                      ((b[6] << 4) | (b[5] & 15)) - 400,
                      b[4] >> 4, b[5] >> 4)]


def test_send():
    for ident, declared in zip(IDS, PACKETS):
        expected = [_expected(ident)]
        for wrong in (False, True):
            rows = _measure(driver.send(ident, wrong))
            result = _decode(rows)
            print("TX", ident, wrong, result)
            assert (result == expected) == (not wrong)
            for row in rows:
                assert row[:8] == bytes.fromhex(declared)[:8]
                assert row[7] == 0
                if wrong:
                    assert row[-1] == 0 and reduce(xor, row, 0) != 0
                else:
                    assert row.hex() == declared


def _burst(first, second, *, jitter=False, final=50000):
    """Construct independent PPM stimulus, in 4-us clocks."""
    wave = bytearray()
    lows = [464 + b*484 for b in first] + [1876] + [464 + b*484 for b in second]
    for i, low in enumerate(lows + [final]):
        mark = 500
        if jitter and i < len(lows):
            mark += (i % 7 - 3)*20
            low += (i % 5 - 2)*36
        wave.extend(b'\x01' * (mark//4))
        wave.extend(bytes(low//4))
    return wave


def _read(signal, wrong=False):
    source = iter(())
    sim = Sim(pads=lambda: next(source, 0))
    driver.arm(sim, wrong)
    start = len(sim.out)
    source = iter(signal)
    result = driver.receive(sim, len(signal))
    assert len(sim.out) == start + len(signal) + 1024
    assert not any(sim.oe) and not any(sim.out)
    assert not any(sim.inp[:start]) and not any(sim.inp[start+len(signal):])
    assert bytes(sim.inp[start:start+len(signal)]) == signal
    print("RX", wrong, start, len(signal), len(sim.out), result)
    return result


def test_receive():
    for skip, ident in enumerate(IDS):
        bits = _bits(_packet(ident))
        signal = _burst(bits[skip:], bits)
        expected = [_expected(ident)]
        for wrong in (False, True):
            result = _read(signal, wrong)
            assert (result == expected) == (not wrong)
            if wrong:
                assert result == []


def test_fields_and_repeats():
    # Every interval nibble, both byte boundaries, negative and positive
    # temperatures, and a repeated burst with no final low inside the input.
    for group in range(0, 16, 4):
        wave = bytearray(37)
        expected = []
        for k in range(group, group+4):
            args = (17*k, 273*k, 273*k-400, 15-k, k)
            bits = _bits(_packet(*args, unused=255-k))
            wave += _burst(bits[k % 3:], bits, jitter=True)
            expected.append(_expected(*args))
        wave += _burst(bits, bits, final=0)
        assert _read(wave) == expected + expected[-1:]


def test_bad_rows_and_recovery():
    good = _bits(_packet(38))
    damaged = good.copy()
    damaged[56] ^= 1  # unused byte is still covered
    bad_rows = [damaged, _bits(_packet(38, kind=16)), _bits(_packet(38, sync=0xFB)),
                good[:3], good[:7], good[:28], good[:-1], good+[0], good[3:]]
    for i in range(0, len(bad_rows), 3):
        # A correct second packet must never rescue an invalid first one.
        signal = bytearray()
        for bad in bad_rows[i:i+3]:
            signal += _burst(bad, good)
        signal += _burst(good, damaged)
        assert _read(signal) == [_expected(38)]


if __name__ == "__main__":
    for test in (test_inputs, test_send, test_receive, test_fields_and_repeats,
                 test_bad_rows_and_recovery):
        start = perf_counter()
        test()
        print(test.__name__, "PASS", round(perf_counter()-start, 3), "s")
