"""Local tests only. Run with pytest or execute directly with Python 3."""
from hashlib import sha256
from itertools import groupby
from time import perf_counter

from mimic.sim import Sim
from mimic import regs as R
from driver import TX_HZ, RX_HZ, DRAIN, arm, receive, send


IDS = (7, 6, 39)


def expected(device):
    return dict(model="Cotech-367959", id=device, battery_ok=1,
                wind_dir_deg=275, wind_avg_m_s=3.7, wind_max_m_s=6.2,
                rain_mm=123.4, temperature_F=68.5, humidity=57,
                light_lux=72931, uvi=4.3, mic="CRC")


def test_draw():
    draw = []
    for i in range(3):
        key = f"5:cotech_36_7959:{i}".encode()
        draw.append(1 + int.from_bytes(sha256(key).digest(), "big") % 63)
    assert tuple(draw) == IDS


def crc(body):
    # Independent polynomial division. Seed XORs the high byte,
    # and the dividend has eight zero bits below the data.
    assert len(body) == 13
    dividend = (int.from_bytes(body, "big") ^ (0xC0 << 96)) << 8
    for k in reversed(range(104)):
        if dividend & (1 << (8 + k)):
            dividend ^= 0x131 << k
    return dividend


def message(body):
    return "111111111010100" + "".join(f"{b:08b}" for b in (*body, crc(body)))


def reference(device):
    # Manually laid out from the declared fixed values.
    body = bytes([device >> 4, (device & 15) * 16 + 4, 37, 62, 19,
                  0x04, 0xD2, 0x84, 0x3D, 57, 0x1C, 0xE3, 43])
    return message(body)


def signal(bits, half, jitter=False):
    result = []
    for i, bit in enumerate(bits):
        first = int(bit)
        delta = (i * 13 % 7 - 3) if jitter else 0
        result.extend([first] * (half + delta))
        result.extend([1-first] * (half - delta))
    return result


def check_wave(sim):
    """Inspect outside the driver. Verify complete timing before comparison."""
    assert TX_HZ == 32000
    assert len(sim.out) == len(sim.inp) == len(sim.pc) == len(sim.oe) == 5917
    assert not any(sim.inp)
    assert sim.oe == [0] * 260 + [1] * (5917 - 260)
    line = sim.line(0)
    assert line == sim.out
    assert line[:349] == [0] * 349
    half = TX_HZ // 2000
    clocks = line[349:349 + 248 * half]
    assert line[349 + 248 * half:] == [0] * (TX_HZ // 20)
    bits = "".join(str(v) for v in clocks[::2 * half])
    assert len(bits) == 124 and signal(bits, half) == clocks
    assert bits[:12] == "000000010100"
    runs = [(level, len(list(samples))) for level, samples in groupby(line)]
    assert runs[0] == (0, 365) and runs[-1][0] == 0
    edges = [365]
    for _, length in runs[1:]:
        edges.append(edges[-1] + length)
    edge_us = [round(t * 1_000_000 / TX_HZ) for t in edges]
    durations = [b - a for a, b in zip(edge_us, edge_us[1:])]
    assert len(durations) % 2 == 0 and 2 <= len(durations) <= 2400
    assert set(durations[:-1]) <= {500, 1000}
    assert durations[-1] == 50000 + int(bits[-1]) * 500
    assert all(1 <= width <= 100000 for width in durations)
    # Attach readout clocks only after checking the complete returned trace.
    assert sim.host.stream_left() == (0, False)
    assert sim.host.bus.read(R.STORE_BANK) == 0
    assert sim.host.bus.read(R.FLEVEL) == 0
    data = int(bits[12:], 2).to_bytes(14, "big")
    print("TX", f"{int(bits, 2):031x}", len(durations)//2, "pairs",
          durations[-1], "us final", "CRC", data[-1] == crc(data[:-1]))
    return bits, data[-1] == crc(data[:-1])


def test_send():
    for device in IDS:
        want = "000000010100" + reference(device)[15:]
        for fault in (False, True):
            bits, valid = check_wave(send(device, wrong=fault))
            assert bits[:-8] == want[:-8]
            matches = bits == want and valid
            assert matches == (not fault)
            if fault:
                assert not valid and bits[-8:] == "11111111"


def listen(samples, wrong=False):
    source = iter(())
    bench = Sim(pads=lambda: next(source, 0))
    arm(bench, wrong=wrong)
    setup = len(bench.oe)
    source = iter(samples)
    rows = receive(bench, len(samples))
    assert len(bench.oe) == setup + len(samples) + DRAIN
    assert not any(bench.oe) and not any(bench.out)
    assert bench.inp == [0]*setup + samples + [0]*DRAIN
    assert bench.host.bus.read(R.STORE_BANK) == 0
    assert bench.host.bus.read(R.FDEBUG) & 0x000f0f00 == 0
    if wrong:
        # SM1 still ran all 112 CRC steps with the faulty bit source.
        assert bench.host.crc_value(8) == 0x2E
    print("RX", setup, len(samples), DRAIN, rows)
    return rows


def test_receive():
    assert RX_HZ == 40000
    for device in IDS:
        # Start exactly at the first rise, as when leading idle isn't recorded.
        samples = signal(reference(device), 20) + [0]*2000
        for fault in (False, True):
            rows = listen(samples, fault)
            matches = rows == [expected(device)]
            assert matches == (not fault)
            if fault:
                assert rows == []


def test_recovery_and_repeats():
    gap = [0]*216  # 5,400 us additional low
    bits = reference(7)
    bad = bits[:-1] + str(1-int(bits[-1]))
    part = signal(bits[:100], 20)
    good = signal(bits, 20, jitter=True)
    other = signal(reference(39), 20)
    samples = (signal(bad, 20) + gap + part + gap + good + gap + good
               + gap + other)
    assert listen(samples) == [expected(7), expected(7), expected(39)]


def test_fields_and_uv_boundary():
    # ID AB, low battery, direction 5, gust 511, average 256,
    # rain 4095, light 4660, biased temperature 123, humidity 0.
    body = bytes.fromhex("0a bb 00 ff 05 0f ff 00 7b 00 12 34")
    base = dict(model="Cotech-367959", id=171, battery_ok=0,
                wind_dir_deg=5, wind_avg_m_s=25.6, wind_max_m_s=51.1,
                rain_mm=409.5, temperature_F=-27.7, humidity=0, mic="CRC")
    for raw in (150, 151):
        want = dict(base, light_lux=4660, uvi=15.0) if raw == 150 else base
        bits = message(body + bytes([raw]))
        assert listen(signal(bits, 20)) == [want]


def test_clock_offsets():
    # Synthetic speed variation, constant within each message.
    for half in (17, 23):
        wire = signal(reference(39), half)
        assert listen([0]*155 + wire) == [expected(39)]


def test_separation():
    bits = reference(6)
    assert listen(signal(bits + bits, 20)) == [expected(6)]
    assert listen(signal(bits[:67], 20) + [0]*80 + signal(bits[67:], 20)) == []


if __name__ == "__main__":
    start = perf_counter()
    for case in (test_draw, test_send, test_receive, test_recovery_and_repeats,
                 test_fields_and_uv_boundary, test_clock_offsets, test_separation):
        case()
        print(case.__name__, "passed", round(perf_counter() - start, 3), "s cumulative")
