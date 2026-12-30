"""Pytest collection or direct unittest execution. Only locally composed inputs."""
import hashlib
import importlib.util
import itertools
import unittest
from pathlib import Path

from mimic.asm import assemble
from mimic.sim import Sim

spec = importlib.util.spec_from_file_location("wh2_driver", Path(__file__).with_name("driver.py"))
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)

SEEDS = (49, 14, 45)
WIRE = (0xff4310ea383c, 0xff40e0ea385a, 0xff42d0ea3880)


def crc8(data):
    """Test oracle only. Byte-wise calculation, independent of Mimic CRC."""
    c = 0
    for byte in data:
        c ^= byte
        for _ in range(8):
            c = ((c << 1) ^ (0x31 if c & 0x80 else 0)) & 255
    return c


def reading(identity, temp, rh, model="Fineoffset-WH2", **extras):
    report = dict(id=identity, temperature_C=temp, model=model, mic="CRC", **extras)
    if rh is not None:
        report["humidity"] = rh
    return report


def row(identity, temp, rh, lead=8, kind=4, extra=None, corrupt=0):
    body = ((kind << 28) | (identity << 20) | (temp << 8) | rh).to_bytes(4, "big")
    packet = body + bytes([crc8(body) ^ corrupt])
    if extra is not None:
        packet += bytes([sum(packet) % 256 if extra == "sum" else extra])
    return "1" * lead + "".join(f"{byte:08b}" for byte in packet)


def pulses(bits, gap=2000, widths=(1500, 500), space=1000, distort=None):
    # Counts are exact here. All synthesized durations are multiples of 5 us.
    data = bytearray()
    for index, bit in enumerate(bits):
        mark = (distort or {}).get(index, widths[int(bit)])
        low = space if index + 1 < len(bits) else gap
        data.extend(b"\1" * (mark // 5))
        data.extend(b"\0" * (low // 5))
    return data


def observed_tx(sim):
    """Return the observed bits and enforce electrical/timing rules for both images."""
    assert driver.TX_HZ == 8000
    assert len(sim.oe) == len(sim.out) == len(sim.inp) == len(sim.pc)
    assert not any(sim.inp)
    assert set(sim.out) == {0, 1}
    assert sim.oe == [0] * 144 + [1] * (len(sim.out) - 144)
    line = sim.line(0)
    assert line == sim.out
    runs = [(level, len(list(group))) for level, group in itertools.groupby(line)]
    assert len(runs) == 97 and runs[0] == (0, 162)
    assert runs[-1] == (0, 400)
    assert all(low == (0, 8) for low in runs[2:-1:2])
    assert all(high in ((1, 4), (1, 12)) for high in runs[1::2])
    # Round absolute edge times as well as checking exact clock counts.
    t = runs[0][1]
    for _, length in runs[1:]:
        width = round((t + length) * 1e6 / driver.TX_HZ) - round(t * 1e6 / driver.TX_HZ)
        assert width == 125 * length and 1 <= width <= 100000
        t += length
    assert t == len(line)
    return int("".join("1" if n == 4 else "0" for _, n in runs[1::2]), 2)


def matches(word, identity):
    packet = word.to_bytes(6, "big")
    return (packet[0] == 255 and packet[1] >> 4 == 4
            and (word >> 28) & 255 == identity
            and (word >> 27) & 1 == 0 and (word >> 16) & 2047 == 234
            and packet[4] == 56 and packet[5] == crc8(packet[1:5]))


class TestWH2(unittest.TestCase):
    def test_mutations(self):
        normal = assemble(driver.SOURCE)
        for change, expected in [
            (("set pins, 1 side 0", "set pins, 0 side 0"), ("wh_send", 14)),
            (("set y, 4                ; type", "set y, 5                ; type"), ("classify", 4)),
        ]:
            altered = driver._programs(change)
            diff = []
            for name, prog in normal.items():
                pairs = zip(prog.instructions, altered[name].instructions, strict=True)
                diff.extend((name, i) for i, (a, b) in enumerate(pairs) if a != b)
            self.assertEqual(diff, [expected])

    def test_transmit(self):
        seeds = []
        for i in itertools.count():
            digest = hashlib.sha256(f"5:fineoffset_WH2:{i}".encode()).digest()
            identity = int.from_bytes(digest, "big") % 63 + 1
            if identity not in seeds:
                seeds.append(identity)
            if len(seeds) == 3:
                break
        self.assertEqual(tuple(seeds), SEEDS)
        for identity, expected in zip(seeds, WIRE):
            for wrong in (False, True):
                with self.subTest(identity=identity, wrong=wrong):
                    sim = driver.send(identity, wrong)
                    result = observed_tx(sim)
                    print("TX", identity, wrong, f"{result:012x}", len(sim.oe))
                    self.assertEqual(matches(result, identity), not wrong)
                    self.assertEqual(result, expected & ~255 if wrong else expected)

    def listen(self, waveform, wrong=False):
        levels = iter(())
        sim = Sim(pads=lambda: next(levels, 0), store=True)
        driver.arm(sim, wrong)
        start = len(sim.oe)
        self.assertEqual(start, 896)
        self.assertEqual(driver.RX_HZ, 200000)
        levels = iter(waveform)
        actual = driver.receive(sim, len(waveform))
        print("RX", len(waveform), wrong, actual)
        self.assertEqual(len(sim.oe) - start, len(waveform) + 9044)
        self.assertFalse(any(sim.oe))
        self.assertFalse(any(sim.out))
        return actual

    def test_receive(self):
        for identity, expected in zip(SEEDS, WIRE):
            bits = row(identity, 234, 56)
            self.assertEqual(int(bits, 2), expected)
            waveform = pulses(bits, gap=50000)
            for wrong in (False, True):
                with self.subTest(identity=identity, wrong=wrong):
                    actual = self.listen(waveform, wrong)
                    self.assertEqual(actual == [reading(identity, 23.4, 56)], not wrong)
                    if wrong:
                        self.assertEqual(actual, [])

    def test_mutant_is_live(self):
        # Type 5 is manufactured here to exercise the faulty comparator.
        waveform = pulses(row(127, 1, 90, kind=5))
        self.assertEqual(self.listen(waveform), [])
        self.assertEqual(self.listen(waveform, True), [reading(127, 0.1, 90)])

    def test_variants_and_repeats(self):
        negative = pulses(row(255, 2048 + 197, 255), gap=1500)
        data = (negative * 2
                + pulses(row(3, 11, 100, 9))
                + pulses(row(61, 0, 0, 7))
                + pulses(row(1, 1000, 52, 7))
                + pulses(row(0, 2049, 10, 7, extra=123))
                + pulses(row(2, 2048 + 301, 255, 7, extra="sum"))
                + pulses(row(70, 507, 255, 7, extra="sum"), gap=0))
        self.assertEqual(self.listen(data), [
            reading(255, -19.7, None), reading(255, -19.7, None),
            reading(3, 1.1, 100, "Fineoffset-TelldusProove"),
            reading(61, -40.0, 0, "Fineoffset-WH5"),
            reading(1, 60.0, 52, "Fineoffset-WH5"),
            reading(0, -0.1, 10, "Fineoffset-WH2A"),
            reading(2, -9.9, None, "TFA-303225", battery_ok=0),
            reading(70, 10.7, None, "TFA-303225", battery_ok=1),
        ])

    def test_reject_then_recover(self):
        good = row(127, 1, 90)
        bad_sum = row(2, 301, 255, 7, extra="sum")
        bad_sum = bad_sum[:-1] + str(1 - int(bad_sum[-1]))
        invalid = [row(127, 1, 90, lead=6), row(127, 1, 90, lead=10),
                   row(127, 1, 90, kind=5), row(127, 1, 90, corrupt=1),
                   row(1, 1001, 35, 7), bad_sum, good[:-1], good + "1",
                   good + "00000000", good[:21]]
        data = bytearray().join(pulses(bits) for bits in invalid)
        for width in (330, 675, 1300, 1670):
            data += pulses(good, distort={0 if width < 1000 else 8: width})
        data += pulses(good, space=1250)
        data += pulses(good, widths=(1340, 340), space=850)
        data += pulses(good, widths=(1660, 660), space=1190, gap=0)
        self.assertEqual(self.listen(data), [reading(127, 0.1, 90)] * 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
