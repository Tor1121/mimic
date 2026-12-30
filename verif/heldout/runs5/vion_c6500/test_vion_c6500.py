"""Independent pin-level checks, also runnable with plain Python."""
import hashlib
import itertools
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import driver
from mimic.sim import Sim


IDS = (42, 10, 4)
DRAIN_CLOCKS = 6118


def _data(identifier, speeds, degrees):
    payload = [identifier >> 8, identifier & 255, *speeds]
    payload.extend(d & 255 for d in degrees)
    payload.append(8 + sum((d >> 8) << (i+4) for i, d in enumerate(degrees)))
    return payload + [sum(payload) % 32]


def _bits(octets):
    return [(byte >> b) & 1 for byte in octets for b in range(8)]


def _expected(identifier, speeds, degrees):
    return {"model": "Vion-C6500", "mic": "CHECKSUM", "id": identifier,
            "wind_avg_km_h": speeds[0] * .5, "wind_max_km_h": speeds[1] * .5,
            "wind_speed_km_h": speeds[2] * .5, "wind_avg_dir_deg": degrees[0],
            "wind_max_dir_deg": degrees[1], "wind_dir_deg": degrees[2]}


def test_registration():
    seeds = []
    for i in itertools.count():
        digest = hashlib.sha256(f"5:vion_c6500:{i}".encode()).digest()
        value = int.from_bytes(digest, "big") % 63 + 1
        if value not in seeds:
            seeds.append(value)
        if len(seeds) == 3:
            break
    assert tuple(seeds) == IDS
    for direction, name, index in (("TX", "pack", 10), ("RX", "verify_sum", 14)):
        good = driver._programs(direction, False)
        bad = driver._programs(direction, True)
        assert good.keys() == bad.keys()
        edits = []
        for k, p in good.items():
            assert len(p.instructions) == len(bad[k].instructions) <= 32
            for i, w in enumerate(p.instructions):
                if w != bad[k].instructions[i]:
                    edits.append((k, i, w, bad[k].instructions[i]))
        assert edits == [(name, index, 0xa0ea, 0xa0e2)]


def _tx_check(sim, identifier):
    # Check every clock from power-on, including setup and the last low.
    n = len(sim.out)
    assert n == len(sim.inp) == len(sim.pc) == len(sim.oe) == 61938
    assert not any(sim.inp)
    assert sim.oe == [0] * 493 + [1] * (n - 493)
    assert set(sim.out) == {0, 1}
    runs = [(v, len(list(g))) for v, g in itertools.groupby(sim.line(0))]
    assert runs[0] == (0, 509)
    assert len(runs) == 343
    bits = []
    for i, ((mark, high), (space, low)) in enumerate(zip(runs[1::2], runs[2::2])):
        assert (mark, space) == (1, 0)
        assert high in (139, 71)
        bits.append(int(high == 71))
        assert low == {7: 400, 89: 400, 170: 25000}.get(i, 210 - high)
    assert bits[:8] == [0, 1] * 4
    assert bits[8:88] == bits[90:170]
    assert bits[88:90] == [0, 0] and bits[170:] == [0]
    octets = [sum(v << j for j, v in enumerate(bits[i:i+8])) for i in range(8, 88, 8)]
    expected = _data(identifier, (25, 52, 37), (315, 123, 359))
    assert octets[:9] == expected[:9]
    return octets, octets == expected


def test_send():
    assert driver.TX_HZ == 500_000
    for value in IDS:
        for wrong in (False, True):
            octets, accepted = _tx_check(driver.send(value, wrong), value)
            print("TX", value, wrong, bytes(octets).hex(" "), accepted, flush=True)
            assert accepted == (not wrong)


def _signal(first, second=None, tails=(2, 1), jitter=0, gap=800, sync=False):
    # Independent synthetic recording. Stop right on the final falling edge.
    rows = [[0, 1] * 4, _bits(first) + [0] * tails[0],
            _bits(first if second is None else second) + [0] * tails[1]]
    data = bytearray()
    for r, row in enumerate(rows):
        for i, bit in enumerate(row):
            high = (142 if bit else 278) + jitter * ((i + 2*r) % 3 - 1)
            low = (278 if bit else 142) + jitter * ((i + r) % 3 - 1)
            if i == len(row) - 1:
                low = gap if r < 2 else 0
            data.extend(b"\x01" * (high // 2))
            if sync and i == len(row) - 1 and r < 2:
                data.extend(bytes(71) + bytes([1]) * 207 + bytes(71))
            else:
                data.extend(b"\x00" * (low // 2))
    return data


def _listen(data, wrong=False):
    assert driver.RX_HZ == 500_000
    source = iter(())
    sim = Sim(pads=lambda: next(source, 0), store=True)
    driver.arm(sim, wrong)
    setup = len(sim.out)
    assert setup == 1044
    source = iter(data)
    answer = driver.receive(sim, len(data))
    assert not any(sim.oe)
    assert not any(sim.out)
    assert len(sim.out) == setup + len(data) + DRAIN_CLOCKS
    assert sim.inp[setup:setup+len(data)] == list(data)
    assert not any(sim.inp[setup+len(data):])
    return answer


CASES = (
    (0x8123, (0, 255, 1), (0, 256, 359)),
    (0x00ff, (14, 60, 27), (257, 255, 94)),
    (0xdea5, (121, 199, 155), (359, 358, 357)),
)


def test_receive():
    for case in CASES:
        data = _signal(_data(*case))
        for wrong in (False, True):
            answer = _listen(data, wrong)
            print("RX", case[0], wrong, len(data), answer, flush=True)
            assert (answer == [_expected(*case)]) == (not wrong)
            if wrong:
                assert answer == []


def test_continuous():
    a, b, c = CASES
    first = _data(*a)
    other = first.copy()
    other[-1] |= 224  # upper three bits of byte 9 do not participate
    data = _signal(first, other, (1, 2), jitter=48, gap=720)
    data += bytes(650) + _signal(_data(*b), tails=(1, 1), gap=920)
    data += bytes(650) + _signal(_data(*c), tails=(2, 2))
    answer = _listen(data)
    print("continuous", len(data), answer, flush=True)
    assert answer == [_expected(*case) for case in CASES]


def test_sync_and_repeats():
    case = CASES[1]
    burst = _signal(_data(*case), sync=True)
    # Two pairs within a burst, then another burst carrying the same reading.
    data = burst + bytes(400) + burst + bytes(750) + burst
    answer = _listen(data)
    print("sync and repeats", len(data), answer, flush=True)
    assert answer == [_expected(*case)] * 2
    assert _listen(bytes(1000)) == []


def test_rejections():
    first = _data(*CASES[0])
    other = first.copy()
    other[0] ^= 128  # still checksums correctly
    changed_check = first.copy()
    changed_check[-1] ^= 16  # bit 76
    invalid = [_signal(first, other), _signal(first, changed_check),
               _signal(changed_check), _signal(first, tails=(0, 1)),
               _signal(first, tails=(2, 3)), _signal(first, gap=1200)]
    for i in range(3):
        degrees = [0, 0, 0]
        degrees[i] = 360
        invalid.append(_signal(_data(1234, (1, 2, 3), degrees)))
    data = bytes(750).join(invalid + [_signal(first)])
    answer = _listen(data)
    print("reject and recover", len(data), answer, flush=True)
    assert answer == [_expected(*CASES[0])]


if __name__ == "__main__":
    for check in (test_registration, test_send, test_receive,
                  test_continuous, test_sync_and_repeats, test_rejections):
        check()
        print(check.__name__, "passed", flush=True)
