"""Independent profile checks. Run with pytest or directly with Python."""
from hashlib import sha256
from itertools import groupby
from time import perf_counter

import driver
from mimic.sim import Sim


IDS = (20, 50, 59)


def expected(identity):
    return [dict(model="Thermor-DG950", id=identity, pairing=0, temperature_C=21.5,
                 rain_rate_mm_h=1.7, wind_dir_deg=90, wind_avg_km_h=33.000,
                 mic="CHECKSUM")]


def weather(identity, whole=21, digit=5, rain=17, direction=7, count=300, coeff=45):
    lo, hi = count % 256, count // 256
    t, f = 195 + whole, 245 + digit
    checksum = 1 + ((t + f) % 256)
    assert checksum <= 255 and 0 <= rain <= 248
    return [255 - identity, t, 255 - rain, checksum, direction, direction,
            255 - lo, 255 - hi, 255 - coeff, 255 - ((lo + hi + coeff) % 256),
            f, 255, 248 - rain]


def pairs(rows):
    result = [(1438, 1000)] * 96
    for index, byte in enumerate(rows):
        result.append((2100, 1000))
        for bit in range(8):
            low = 1000 if bit < 7 else (50000 if index == len(rows) - 1 else 4500)
            result.append((680 if byte & (1 << bit) else 2100, low))
    return result


def listen(bursts, wrong=False, *, cut_idle=False, jitter=0):
    samples = bytearray()
    elapsed = 0
    for burst in bursts:
        for i, (mark, space) in enumerate(burst):
            offset = jitter * (i % 3 - 1)
            for level, us in ((1, mark + offset), (0, space - offset)):
                elapsed += us
                end = round(elapsed * driver.RX_HZ / 1_000_000)
                samples.extend(bytes([level]) * (end - len(samples)))
    if cut_idle:
        samples = samples.rstrip(b'\0')
    source = iter(())
    sim = Sim(pads=lambda: next(source, 0))
    driver.arm(sim, wrong)
    start = len(sim.oe)
    assert start == 1397
    source = iter(samples)
    readings = driver.receive(sim, len(samples))
    assert not any(sim.oe) and not any(sim.out)
    assert len(sim.oe) == start + len(samples) + driver.DRAIN
    print("RX", wrong, start, len(samples), len(sim.oe), readings, flush=True)
    return readings


def test_seeds_and_programs():
    seen = []
    i = 0
    while len(seen) < 3:
        digest = sha256(f"5:thermor:{i}".encode()).digest()
        identity = int.from_bytes(digest, "big") % 63 + 1
        if identity not in seen:
            seen.append(identity)
        i += 1
    assert tuple(seen) == IDS
    programs = driver.assemble(driver._SOURCE)
    assert all(0 < len(p.instructions) <= 32 for p in programs.values())
    assert programs["rx_block"].symbols["data_row"] == 15


def check_pads(sim):
    # Retain setup. Check pad direction and the level on every clock.
    total = len(sim.out)
    assert len(sim.oe) == len(sim.inp) == len(sim.pc) == total
    assert not any(sim.inp)
    assert all(level in (0, 1) for level in sim.out)
    drive = sim.oe.index(1)
    first = sim.out.index(1)
    assert 0 < drive < first
    assert (drive, first) == (515, 531)
    assert sim.oe == [0] * drive + [1] * (total - drive)
    assert sim.line(0) == sim.out
    runs = [sum(1 for _ in group) for _, group in groupby(sim.out[first:])]
    assert len(runs) == 426
    assert driver.TX_HZ == 500000
    assert all(1 <= n * 2 <= 100000 for n in runs)
    timing = [(h * 2, l * 2) for h, l in zip(runs[::2], runs[1::2])]
    print("TX clocks, OE, first, mark through final low (us)",
          total, drive, first, (total - first) * 2, flush=True)
    return timing


def test_send():
    for identity in IDS:
        reference = pairs(weather(identity))
        for wrong in (False, True):
            sim = driver.send(identity, wrong)
            actual = check_pads(sim)
            assert (actual == reference) == (not wrong)
            # Even the mutant must emit a complete timed message.
            wire_id = 255 - identity if wrong else identity
            assert actual == pairs(weather(wire_id))
            print("TX", wrong, weather(wire_id), flush=True)
            del sim


def test_receive():
    for identity in IDS:
        source = [pairs(weather(identity))]
        for wrong in (False, True):
            got = listen(source, wrong)
            assert (got == expected(identity)) == (not wrong)
            assert got == expected(255 - identity if wrong else identity)


def test_pairing_and_repeats():
    pair = [255, 198, 198, 0, 198, 198, 198, 198, 198, 0, 198, 255, 0]
    source = [pairs(pair), pairs(weather(50)), pairs(weather(50)), pairs(pair)]
    short = [dict(model="Thermor-DG950", id=57, pairing=1, mic="CHECKSUM")]
    assert listen(source, jitter=80, cut_idle=True) == short + expected(50) * 2 + short
    assert listen([pairs(pair)], True) == [dict(short[0], id=198)]


def test_units_and_omissions():
    low = weather(30, 0, 8, 248, 0x9d, 123, 15)
    absent = weather(31, -5, 0, 0, 0xff, 0, 0)
    absent[5] = 17
    high = weather(0, 12, 3, 25, 0x2f, 65535, 255)
    high[11] = 0
    calm = weather(32, 18, 4, 1, 0x80, 1, 200)
    calm[5] = 255
    common = dict(model="Thermor-DG950", pairing=0, mic="CHECKSUM")
    assert listen(list(map(pairs, [low, absent, high, calm]))) == [
        dict(common, id=30, temperature_C=0.8, rain_rate_mm_h=24.8,
             wind_dir_deg=0, wind_avg_km_h=20.429),
        dict(common, id=31, temperature_C=-5.0, rain_rate_mm_h=0.0),
        dict(common, id=0, temperature_C=12.3, rain_rate_mm_h=2.5,
             wind_dir_deg=292, wind_avg_km_h=7185.750),
        dict(common, id=32, temperature_C=18.4, rain_rate_mm_h=0.1,
             wind_avg_km_h=0.0),
    ]


def test_rejection_and_recovery():
    rows = weather(20)
    bad = []
    for index in (1, 2, 3, 5, 6, 7, 8, 9, 10, 12):
        changed = rows.copy()
        changed[index] ^= 1
        bad.append(pairs(changed))
    broken = pairs(rows)
    broken[96] = (680, 1000)              # invalid prefix
    joined = pairs(rows)
    joined[104] = (joined[104][0], 1000)  # missing separator
    bad.extend([broken, joined, pairs(rows[:-1]), pairs(rows + [255])])
    # A good frame after all the damage must still be delivered.
    assert listen(bad + [pairs(rows)]) == expected(20)


if __name__ == "__main__":
    start_time = perf_counter()
    for case in (test_seeds_and_programs, test_send, test_receive,
                 test_pairing_and_repeats, test_units_and_omissions,
                 test_rejection_and_recovery):
        start = perf_counter()
        case()
        print(case.__name__, "PASS", round(perf_counter() - start, 3), flush=True)
    print("Total seconds", round(perf_counter() - start_time, 3))
