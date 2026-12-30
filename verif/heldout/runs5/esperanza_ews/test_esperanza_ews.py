"""Independent stimulus and full pad comparisons. Run with pytest or Python."""
from hashlib import sha256
from itertools import groupby
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "sw"))
from mimic.sim import Sim
from driver import DRAIN, RX_HZ, TX_HZ, arm, receive, send


def reading(sensor, channel, tenths, humidity, ok):
    return dict(model="Esperanza-EWS", id=sensor, channel=channel, battery_ok=ok,
                temperature_F=tenths / 10, humidity=humidity, mic="CRC")


def row(sensor, channel, tenths, humidity, ok, reserved=0, extra_flags=0):
    # Polynomial long division, independent of the PIO residue check.
    temp = f"{tenths + 900:03x}"[::-1]
    rh = f"{humidity:02x}"[::-1]
    data = f"{sensor:08b}{reserved:02b}{channel - 1:02b}{int(temp + rh, 16):020b}"
    remainder = int(data, 2) << 4
    for degree in range(35, 3, -1):
        if remainder & (1 << degree):
            remainder ^= 0x13 << (degree - 4)
    flags = 4 * (1 - ok) | extra_flags
    return "00" + data + f"{flags:04b}{remainder ^ flags:04b}"


def burst(rows):
    pairs = []
    for bits in rows:
        pairs += [(500, 7000)] * 2
        pairs.extend((500, 4000 if bit == "1" else 2000) for bit in bits)
    return pairs + [(500, 7000), (500, 50000)]


def test_seeds_and_transmission():
    ids = []
    i = 0
    while len(ids) < 3:
        digest = sha256(f"5:esperanza_ews:{i}".encode()).digest()
        sensor = 1 + int.from_bytes(digest, "big") % 63
        if sensor not in ids:
            ids.append(sensor)
        i += 1
    assert ids == [56, 58, 49]
    assert TX_HZ == 4000
    for sensor in ids:
        bits = row(sensor, 3, 723, 54, 1)
        expected = burst([bits] * 6)
        assert len(bits) == 42 and len(expected) == 266
        for wrong in (False, True):
            sim = send(sensor, wrong)
            n = len(sim.out)
            assert len(sim.pc) == len(sim.inp) == len(sim.oe) == n
            assert sim.inp == [0] * n
            assert sim.oe == [0] * 290 + [1] * (n - 290)
            assert sim.out == sim.line(0)
            runs = [(v, len(list(g))) for v, g in groupby(sim.line(0))]
            assert runs[0] == (0, 296)
            assert [v for v, _ in runs[1:]] == [1, 0] * 266
            lengths = [k * 250 for _, k in runs[1:]]
            actual = list(zip(lengths[::2], lengths[1::2]))
            assert all(1 <= k <= 100000 for k in lengths)
            matches = actual == expected
            print("TX", sensor, "fault", wrong, "clocks", n, "match", matches, bits)
            assert matches == (not wrong)
            if wrong:
                # The comparison failed specifically at the integrity bits.
                assert actual == burst([bits[:-4] + "0000"] * 6)


def playback(pairs, wrong=False):
    # Only this test bench builds a stimulus. The driver receives an opaque Sim.
    wave = bytearray()
    for mark, space in pairs:
        wave.extend(b"\1" * round(mark * RX_HZ / 1_000_000))
        wave.extend(b"\0" * round(space * RX_HZ / 1_000_000))
    samples = iter(())
    sim = Sim(store=True, pads=lambda: next(samples, 0))
    arm(sim, wrong)
    setup = len(sim.oe)
    samples = iter(wave)
    result = receive(sim, len(wave))
    assert setup == 458 and DRAIN == 3072
    assert len(sim.oe) == setup + len(wave) + DRAIN
    assert not any(sim.oe) and not any(sim.out)
    print("RX", "fault", wrong, "input", len(wave), "total", len(sim.oe), result)
    return result


def test_reception():
    assert RX_HZ == 40000
    a = (56, 3, 723, 54, 1)
    b = (213, 4, -121, 0, 0)
    c = (129, 1, 1034, 100, 1)
    for messages in [(a,), (b,), (c, c, b)]:
        expected = [reading(*m) for m in messages]
        pairs = []
        for m in messages:
            train = burst([row(*m)] * 6)
            if m == c:
                # Uneven marks, with spaces on both sides of nominal.
                train = [(400 + 50 * (i % 5), gap + 125 * (i % 5 - 2))
                         for i, (_, gap) in enumerate(train)]
            pairs.extend(train)
        for wrong in (False, True):
            got = playback(pairs, wrong)
            assert (got == expected) == (not wrong)
            if wrong:
                assert got == [dict(m, battery_ok=1 - m["battery_ok"]) for m in expected]


def test_malformed_rows():
    fields = (77, 2, 315, 89, 0)
    valid = row(*fields)
    bad_crc = valid[:-1] + str(1 - int(valid[-1]))
    malformed = ["1" + valid[1:], row(*fields, reserved=1), row(*fields, extra_flags=1),
                 bad_crc, valid[:-1], valid + "0"]
    assert playback(burst(malformed)) == []
    assert playback(burst([bad_crc] + [valid] * 5)) == [reading(*fields)]


if __name__ == "__main__":
    test_seeds_and_transmission()
    test_reception()
    test_malformed_rows()
