"""Independent profile oracle and synthetic input bench. Also runs as unittest."""
from hashlib import sha256
from itertools import groupby
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[3] / "sw")]

import driver
from mimic.sim import Sim


SEEDS = (18, 24, 32)
FRAMES = ("fa8289a2d6ffb", "fa828b22d409c", "fa828d22ddbf7")


def transform(word, body):
    key = 0xDD38
    for bit in body:
        if bit == "1":
            word ^= key
        key = (key >> 1) ^ (0x8810 if key & 1 else 0)
    return word


def reference(first, second=25, state=2, ident=4660):
    body = f"{state:04b}{first+532:010b}{second+532:010b}"
    logical = f"{0xFA8:012b}{body}{transform(ident, body):016b}"
    pairs = "".join("01" if bit == "1" else "10" for bit in logical)
    return pairs


def reading(first, second=25, state=2, ident=4660):
    return dict(model="Maverick-ET73x", id=ident,
                status="init" if state == 7 else "default" if state == 2 else "unknown",
                temperature_1_C=first, temperature_2_C=second)


def levels(pairs, half=23):
    # Interleaved first and complementary second levels, including
    # the low half hidden in the idle before the first rising edge.
    return [level for bit in pairs for level in (int(bit), 1-int(bit))
            for _ in range(half)]


def exercise(pads, wrong=False):
    source = iter(())
    sim = Sim(pads=lambda: next(source, 0))
    driver.arm(sim, wrong)
    setup = len(sim.out)
    assert setup == 533
    source = iter(pads)
    rows = driver.receive(sim, len(pads))
    assert len(sim.out) == setup + len(pads) + driver.DRAIN
    assert not any(sim.oe) and not any(sim.out)
    assert sim.inp == [0]*setup + pads + [0]*driver.DRAIN
    return rows


class TestMaverick(unittest.TestCase):
    def test_seeds_and_constants(self):
        values = []
        i = 0
        while len(values) < 3:
            digest = sha256(f"5:maverick_et73x:{i}".encode()).digest()
            value = 5 + int.from_bytes(digest, "big") % 31
            if value not in values:
                values.append(value)
            i += 1
        self.assertEqual(tuple(values), SEEDS)
        self.assertEqual(i, 3)
        self.assertEqual((driver.TX_HZ, driver.RX_HZ), (100000, 100000))
        for addr, key in enumerate(driver._KEYS):
            self.assertEqual(key, transform(0, f"{1 << addr:024b}"))

    def observe_tx(self, sim):
        # The same checks and extraction apply to both PIO images.
        self.assertEqual(len(sim.out), 12323)
        self.assertFalse(any(sim.inp))
        self.assertEqual(sim.oe, [0]*477 + [1]*(12323-477))
        wire = sim.line(0)
        self.assertEqual(sim.out, wire)
        self.assertEqual(wire.index(1), 2562)
        self.assertEqual(wire[-5000:], [0]*5000)
        spans = [(k, len(list(g))*10) for k, g in groupby(wire[2562:])]
        self.assertTrue(1 <= len(spans)//2 <= 1200)
        self.assertEqual(len(spans) % 2, 0)
        for i, (mark, us) in enumerate(spans):
            self.assertEqual(mark, 1-i%2)
            self.assertTrue(1 <= us <= 100000)
            if i < len(spans)-1:
                self.assertIn(us, [230, 460])
            else:
                self.assertIn(us, [50000, 50230])
        samples = wire[2539:-5000]
        self.assertEqual(len(samples), 104*46)
        halves = samples[::23]
        self.assertEqual(samples, [bit for bit in halves for _ in range(23)])
        for a, b in zip(halves[::2], halves[1::2]):
            self.assertNotEqual(a, b)
        mid = "".join(map(str, halves[::2]))
        self.assertEqual(int(mid[:24], 2), 0x55666A)
        logical = "".join({"01": "1", "10": "0"}[mid[i:i+2]]
                          for i in range(0, len(mid), 2))
        self.assertEqual(len(logical), 52)
        self.assertEqual(int(logical[:12], 2), 0xFA8)
        word = transform(int(logical[36:], 2), logical[12:36])
        parsed = reading(int(logical[16:26], 2)-532, int(logical[26:36], 2)-532,
                         int(logical[12:16], 2), word)
        return [parsed], f"{int(logical, 2):013x}", len(spans)//2, spans[-1][1]

    def test_send(self):
        for value, frame in zip(SEEDS, FRAMES):
            for wrong in (False, True):
                with self.subTest(value=value, wrong=wrong):
                    sim = driver.send(value, wrong)
                    got, bits, pairs, space = self.observe_tx(sim)
                    print("TX", value, wrong, bits, pairs, space, got)
                    self.assertEqual(got == [reading(value)], not wrong)
                    self.assertEqual(bits == frame, not wrong)
                    self.assertEqual(got, [reading(value, ident=38155 if wrong else 4660)])
                    intended = [0]*2539 + levels(reference(value)) + [0]*5000
                    self.assertEqual(sim.line(0) == intended, not wrong)

    def test_receive(self):
        for value in SEEDS:
            signal = levels(reference(value))[23:] + [0]*5000
            for wrong in (False, True):
                with self.subTest(value=value, wrong=wrong):
                    got = exercise(signal, wrong)
                    print("RX", value, wrong, got)
                    self.assertEqual(got == [reading(value)], not wrong)
                    self.assertEqual(got, [reading(value, ident=38155 if wrong else 4660)])

    def test_wakes_and_repeats(self):
        fields = (-4, 103, 7, 0xBEEF)
        wake = ([1]*23 + [0]*477)*8
        copy = levels(reference(*fields))
        signal = (wake + copy + [0]*500)*4
        self.assertEqual(exercise(signal), [reading(*fields)]*4)

    def test_range_order_and_drift(self):
        cases = [(-532, 491, 0, 0), (491, 491, 15, 65535),
                 (0, -43, 2, 165), (1, 100, 7, 0x8001)]
        signal = []
        for fields, half in zip(cases, (21, 23, 25, 22)):
            row = levels(reference(*fields), half)
            for i, (mark, g) in enumerate(groupby(row)):
                signal += [mark]*(len(list(g)) + i%5 - 2)
            signal += [0]*450
        self.assertEqual(exercise(signal), [reading(*f) for f in cases])

    def test_reject_then_recover(self):
        pairs = reference(24)
        invalid = [pairs[:8] + "10" + pairs[10:],   # bad constant
                   pairs[:42] + "00" + pairs[44:],  # not a valid pair
                   pairs[:64] + "11" + pairs[66:],
                   pairs[:-2], pairs + "10"]
        signal = []
        for bad in invalid:
            signal += levels(bad) + [0]*500
        # Changing the identity word is allowed. It must change the
        # result, not cause a checksum rejection.
        changed = pairs[:-2] + ("01" if pairs[-2:] == "10" else "10")
        signal += levels(changed)
        self.assertEqual(exercise(signal), [reading(24, ident=4661)])

    def test_reset_boundary(self):
        # A second mark in the row before reset must spoil it. Start a
        # fresh chip per gap, including both possible final levels.
        for value in (18, 24):
            row = levels(reference(value))
            while not row[-1]:
                row.pop()
            for gap in (399, 401):
                with self.subTest(value=value, gap=gap):
                    got = exercise(row + [0]*gap + [1]*23)
                    self.assertEqual(got, [] if gap == 399 else [reading(value)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
