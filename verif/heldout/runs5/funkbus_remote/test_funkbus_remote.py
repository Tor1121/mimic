"""Independent bench. Run with pytest, or directly with Python offline."""
from functools import reduce
from hashlib import sha256
from itertools import groupby
from operator import xor
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "sw"))
sys.path.insert(0, str(HERE))

import driver
from mimic.asm import assemble
from mimic.sim import Sim

SEEDS = (25, 3, 31)


def reading(identifier, battery_ok=1, command=5, group=2, action=1,
            repeat=0, longpress=1):
    return dict(model="Funkbus-Remote", type=4, subtype=3, id=identifier,
                battery_ok=battery_ok, command=command, group=group, action=action,
                repeat=repeat, longpress=longpress, mic="CHECKSUM")


def payload(r):
    fields = [(r["type"], 4), (r["subtype"], 4), (r["id"], 20), (0, 2),
              (1 - r["battery_ok"], 1), (0, 2), (r["command"], 3),
              (r["group"], 2), (0, 1), (r["action"], 2), (r["repeat"], 1),
              (r["longpress"], 1)]
    return "".join(format(value, f"0{width}b")[::-1] for value, width in fields)


def fold(bits):
    assert len(bits) == 43
    padded = bits + "0"
    return reduce(xor, (int(padded[i:i+4], 2) for i in range(0, 44, 4)))


def protect(bits):
    n = fold(bits)
    check = 0
    for mask, column in zip((8, 4, 2, 1), (12, 2, 8, 3)):
        if n & mask:
            check ^= column
    return bits + str(bits.count("1") % 2) + format(check, "04b")


def flip(bits, index):
    return bits[:index] + str(1 - int(bits[index])) + bits[index+1:]


def samples(bits, half, idle, *, sync=False, jitter=False):
    """Construct local stimulus, or a complete reference from first mark."""
    wire = bytearray()
    widths = [8 * half] if sync else []
    for b in bits:
        widths.extend([half, half] if b == "1" else [2 * half])
    for i, width in enumerate(widths):
        if jitter and width <= 2 * half:
            width += ((i * 7) % 25) - 12
        wire.extend([1 - i % 2] * width)
    if len(widths) % 2 == 0:
        wire.extend([1] * (3 * half))
    wire.extend([0] * idle)
    return wire


def stimulus(r, **options):
    return samples(protect(payload(r)), 40, 240, **options)


def listen(wire, wrong=False):
    it = iter(())
    sim = Sim(store=True, pads=lambda: next(it, 0))
    driver.arm(sim, wrong)
    setup = len(sim.oe)
    it = iter(wire)
    result = driver.receive(sim, len(wire))
    assert setup == 811
    assert len(sim.oe) == setup + len(wire) + 1024
    assert not any(sim.oe)
    return result


class TestFunkbus(unittest.TestCase):
    def test_seed_and_mutations(self):
        seeds = []
        i = 0
        while len(seeds) < 3:
            digest = sha256(f"5:funkbus_remote:{i}".encode()).digest()
            value = int.from_bytes(digest, "big") % 63 + 1
            if value not in seeds:
                seeds.append(value)
            i += 1
        self.assertEqual(tuple(seeds), SEEDS)
        original = assemble(driver.SOURCE)
        for direction, name, label in [(True, "fields_tx", "command_tx"),
                                        (False, "publish", "battery_rx")]:
            mutant = driver._setup(Sim(store=True).host, direction, True)
            changes = [(key, j) for key in original for j, word in
                       enumerate(original[key].instructions)
                       if word != mutant[key].instructions[j]]
            self.assertEqual(changes, [(name, original[name].public[label])])

    def test_send(self):
        self.assertEqual(driver.TX_HZ, 20_000)
        for identifier in SEEDS:
            expected = samples(protect(payload(reading(identifier))), 10, 1000)
            for wrong in (False, True):
                sim = driver.send(identifier, wrong)
                self.assertEqual(len(sim.out), 2980)
                self.assertFalse(any(sim.inp))
                self.assertEqual(sim.oe, [0] * 987 + [1] * (2980 - 987))
                self.assertEqual(sim.out, sim.line(0))
                line = bytes(sim.line(0))
                start = line.index(1)
                trace = line[start:]
                runs = [(k, len(list(g))) for k, g in groupby(trace)]
                self.assertIn(start, (990, 1020))
                self.assertEqual(runs[-1], (0, 1000))
                self.assertEqual(len(runs) % 2, 0)
                self.assertTrue(1 <= len(runs) // 2 <= 1200)
                self.assertTrue(all(1 <= n * 50 <= 100000 for _, n in runs))
                self.assertEqual(trace == expected, not wrong)
                # A wrong run must still be a complete, correctly timed message.
                r = reading(identifier, command=4 if wrong else 5)
                bits = protect(payload(r))
                self.assertEqual(trace, samples(bits, 10, 1000))
                print("TX", identifier, wrong, bits, "fold", fold(bits[:43]),
                      "start", start, "pairs", len(runs) // 2, flush=True)

    def test_receive(self):
        self.assertEqual(driver.RX_HZ, 80_000)
        for identifier in SEEDS:
            r = reading(identifier)
            wire = samples(protect(payload(r)), 40, 4000)
            for wrong in (False, True):
                result = listen(wire, wrong)
                self.assertEqual(result == [r], not wrong)
                self.assertEqual(result, [dict(r, battery_ok=int(not wrong))])
                print("RX", identifier, wrong, result, flush=True)

    def test_repeats_and_drain(self):
        rows = [reading(0x9ABCD, 0, 7, 1, 2, 0, 0),
                reading(0x9ABCD, 0, 7, 1, 2, 1, 0),
                reading(0x9ABCD, 0, 7, 1, 2, 1, 1),
                reading(25)]
        wire = bytearray(17)
        for i, r in enumerate(rows):
            wire += stimulus(r, sync=(i == 1), jitter=(i < 3))
        # The final falling edge is the first sample of the post-recording idle.
        self.assertEqual(listen(wire[:-240]), rows)

    def test_full_fold_and_first_48(self):
        rows = [reading(0xFFFF0 + i, 0, 0, 3, 3, 1, 1) for i in range(16)]
        self.assertEqual({fold(payload(r)) for r in rows}, set(range(16)))
        wire = bytearray()
        for r in rows:
            wire += samples(protect(payload(r)) + "10100", 40, 240)
        self.assertEqual(listen(wire), rows)

    def test_invalid_then_recover(self):
        r = reading(0xC02D3)
        data = payload(r)
        bits = protect(data)
        # Recompute both checks to isolate the header and reserved-bit guards.
        cases = [protect(flip(data, i)) for i in (0, 4, 28, 29, 31, 32, 38)]
        cases += [flip(bits, i) for i in (16, 43, 44, 45, 46, 47)]
        cases.append(bits[:31])
        wire = bytearray()
        for damaged in cases:
            wire += samples(damaged, 40, 240)
        # Unpaired short before a double, then a complete valid row.
        wire += bytearray([1] * 40 + [0] * 80 + [1] * 120 + [0] * 240)
        wire += stimulus(r)
        self.assertEqual(listen(wire), [r])


if __name__ == "__main__":
    unittest.main(verbosity=2)
