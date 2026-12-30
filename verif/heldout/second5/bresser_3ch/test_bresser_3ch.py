"""Pin checks against BRIEF5, entirely local. Also executable without pytest."""

import hashlib
from itertools import groupby

from mimic.sim import Sim
import driver


IDS = (34, 9, 8)


def reading(sensor, channel=2, battery=1, button=0, tenths=700, humidity=55):
    return dict(model="Bresser-3CH", id=sensor, channel=channel,
                battery_ok=battery, button=button, temperature_F=tenths / 10,
                humidity=humidity, mic="CHECKSUM")


def reported(msg):
    return {k: v for k, v in msg.items() if k != "button"}


def packet(message, corrupt=False):
    """Fixture construction from the logical specification, test bench only."""
    header = (1 - message["battery_ok"]) * 8 + message["button"] * 4 + message["channel"]
    biased = round(message["temperature_F"] * 10) + 900
    body = bytes([message["id"], header * 16 + biased // 256, biased % 256,
                  message["humidity"]])
    return body + bytes([(sum(body) % 256) ^ int(corrupt)])


def row(data, tail="", syncs=4):
    bits = "".join(f"{byte:08b}" for byte in data) + tail
    return [(750, 750)] * syncs + [(250, 500) if b == "0" else (500, 250) for b in bits]


def burst(message, copies=3, tail="", corrupt=False, syncs=4):
    pairs = row(packet(message, corrupt), tail, syncs) * copies
    pairs[-1] = (pairs[-1][0], 50000)
    return pairs


def test_seeds_and_instructions():
    seeds = []
    i = 0
    while len(seeds) < 3:
        digest = hashlib.sha256(f"5:bresser_3ch:{i}".encode()).digest()
        value = 1 + int.from_bytes(digest, "big") % 63
        if value not in seeds:
            seeds.append(value)
        i += 1
    assert tuple(seeds) == IDS
    for good, bad, pc in [("compose", "compose_bad", 17), ("verify_sum", "verify_bad", 12)]:
        a, b = [driver._PROGRAMS[k].instructions for k in (good, bad)]
        assert len(a) == len(b) <= 32
        assert [i for i in range(len(a)) if a[i] != b[i]] == [pc]
        print(good, pc, hex(a[pc]), hex(b[pc]))


def inspect_tx(sim):
    assert not any(sim.inp)
    assert len(sim.oe) == len(sim.out) == len(sim.inp) == len(sim.pc)
    assert set(sim.out) == {0, 1}
    first = sim.out.index(1)
    drive = sim.oe.index(1)
    assert 0 < drive < first
    assert sim.oe == [0] * drive + [1] * (len(sim.out) - drive)
    assert sim.line(0) == sim.out
    ticks = [len(list(g)) for _, g in groupby(sim.line(0)[first:])]
    assert len(ticks) == 264 and sim.out[-1] == 0
    times = []
    clock = first
    for run in ticks:
        end = clock + run
        duration = round(end * 1e6 / driver.TX_HZ) - round(clock * 1e6 / driver.TX_HZ)
        assert 1 <= duration <= 100000
        assert duration * driver.TX_HZ == run * 1_000_000
        times.append(duration)
        clock = end
    pairs = list(zip(times[::2], times[1::2]))
    decoded = []
    for start in (0, 44, 88):
        assert pairs[start:start+4] == [(750, 750)] * 4
        bits = ""
        for j in range(start+4, start+44):
            mark, space = pairs[j]
            assert mark in (250, 500)
            assert space == (50000 if j == 131 else 750 - mark)
            bits += "1" if mark == 500 else "0"
        decoded.append(int(bits, 2).to_bytes(5, "big"))
    assert decoded[0] == decoded[1] == decoded[2]
    data = decoded[0]
    check_ok = sum(data[:4]) % 256 == data[4]
    return pairs, data, check_ok, (drive, first, len(sim.out))


def test_send():
    for sensor in IDS:
        target = reading(sensor)
        expected = burst(target)
        for wrong in (False, True):
            pairs, data, check_ok, clocks = inspect_tx(driver.send(sensor, wrong))
            print("TX", sensor, wrong, data.hex(), clocks, check_ok)
            assert data[:4] == packet(target)[:4]
            assert data[4] == (packet(target)[4] ^ (255 if wrong else 0))
            assert check_ok == (not wrong)
            assert (pairs == expected) == (not wrong)


def listen(pairs, wrong=False, jitter=False, trim=False):
    """Fresh chip with low idle. Only its callback consumes the stimulus."""
    samples = bytearray()
    for i, (mark, space) in enumerate(pairs):
        delta = (-4, 0, 4, 2, -2)[i % 5] if jitter else 0
        samples.extend([1] * (round(mark * driver.RX_HZ / 1e6) + delta))
        if not trim or i + 1 != len(pairs):
            samples.extend([0] * (round(space * driver.RX_HZ / 1e6) - delta))
    source = iter(())
    sim = Sim(pads=lambda: next(source, 0), store=True)
    driver.arm(sim, wrong)
    setup = len(sim.out)
    source = iter(samples)
    got = driver.receive(sim, len(samples))
    assert len(sim.out) == setup + len(samples) + driver.DRAIN
    assert not any(sim.oe) and not any(sim.out)
    assert sim.inp == [0]*setup + list(samples) + [0]*driver.DRAIN
    print("RX", wrong, (setup, len(samples), driver.DRAIN), got)
    return got


def test_receive():
    for sensor in IDS:
        msg = reading(sensor)
        pairs = burst(msg)
        for wrong in (False, True):
            got = listen(pairs, wrong)
            assert (got == [reported(msg)]) == (not wrong)
            if wrong:
                assert got == []


def test_boundaries_and_order():
    lo = reading(255, 1, 0, 1, -200, 0)
    hi = reading(202, 3, 0, 0, 1600, 110)
    mid = reading(0, 2, 1, 1, -1, 80)
    # Two equal but separate bursts, extra rows in one burst and 0..2 trailing bits.
    pairs = (burst(lo, tail="01") + burst(lo, tail="0") +
             burst(mid, copies=6) + burst(hi))
    assert listen(pairs, jitter=True, trim=True) == list(map(reported, [lo, lo, mid, hi]))


def test_separators():
    msg = reading(51, 3, 0, 1, 1345, 101)
    part = row(packet(msg))
    # 900 us ends the row but leaves the burst open. 1500 us resets it.
    def separated(gap):
        return part[:-1] + [(part[-1][0], gap)]
    assert listen(separated(900) * 2 + burst(msg, copies=1)) == [reported(msg)]
    assert listen(separated(1500) * 2 + burst(msg, copies=1)) == []
    short = part[:20] + row(packet(msg), syncs=1)
    assert listen(short + burst(msg, copies=2)) == []


def test_rejection():
    msg = reading(45)
    other = reading(44)
    mixed = row(packet(msg)) + row(packet(other)) + burst(msg, copies=1)
    for bad in (burst(msg, corrupt=True), burst(msg, copies=2), mixed,
                burst(msg, syncs=3), burst(msg, tail="101"),
                burst(reading(3, channel=0)), burst(reading(4, humidity=111)),
                burst(reading(5, tenths=-201)), burst(reading(6, tenths=1601))):
        assert listen(bad) == []


if __name__ == "__main__":
    for test in (test_seeds_and_instructions, test_send, test_receive,
                 test_boundaries_and_order, test_separators, test_rejection):
        test()
        print("PASS", test.__name__)
