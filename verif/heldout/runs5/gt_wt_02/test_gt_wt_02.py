"""Offline pytest suite. Also executable with unittest alone.

Only this bench constructs samples or reads traces. All receive stimuli
are synthetic and independent of send().
"""

import hashlib
import itertools
import unittest

import driver
from mimic.sim import Sim


IDS = (53, 29, 23)
CHECKS = (63, 5, 63)


def reading(identity, battery_ok=1, button=0, channel=2, temperature=-4.2, rh=55):
    return {"model": "GT-WT02", "id": identity, "battery_ok": battery_ok,
            "button": button, "channel": channel, "temperature_C": temperature,
            "humidity": rh, "mic": "CHECKSUM"}


def row(identity, low=0, button=0, ch=1, temp=-42, rh=55, *, damage=False):
    """Make a row from independent wire fields, including out-of-range ones."""
    data = f"{identity:08b}{low:b}{button:b}{ch:02b}{temp % 4096:012b}{rh:07b}"
    assert len(data) == 31
    padded = data + "0"
    check = sum(int(padded[i:i+4], 2) for i in range(0, 32, 4)) % 64
    return data + format(check ^ int(damage), "06b")


def burst(*rows, jitter=False, tail=1600):
    # 32 kHz: 16 / 80 / 160 / 320 clocks, plus the terminal mark.
    assert driver.RX_HZ == 32000
    wave = []
    for i, symbol in enumerate("|".join(rows)):
        delta = (i * 7 % 13) - 6 if jitter else 0
        wave.extend([1] * (16 + delta // 2))
        wave.extend([0] * ({"0": 80, "1": 160, "|": 320}[symbol] + delta))
    return wave + [1] * 16 + [0] * tail


def capture(samples, wrong=False):
    source = iter(())
    sim = Sim(pads=lambda: next(source, 0), store=True)
    driver.arm(sim, wrong)
    start = len(sim.inp)
    source = iter(samples)
    result = driver.receive(sim, len(samples))
    assert start == 876
    assert sim.inp == [0] * start + samples + [0] * driver.DRAIN_CLOCKS
    assert not any(sim.oe) and not any(sim.out)
    return result


def inspect_tx(sim):
    """Check physical envelope, decode both rows, return an empty list on bad MIC."""
    assert driver.TX_HZ == 10000
    assert not any(sim.inp)
    assert sim.oe == [0] * 231 + [1] * (len(sim.out) - 231)
    assert sim.line(0) == sim.out
    runs = [(level, len(list(group))) for level, group in itertools.groupby(sim.out)]
    assert runs[0][0] == 0 and runs[0][1] > 231
    assert len(runs) == 153 and runs[1::2] == [(1, 5)] * 76
    assert all(level == 0 for level, _ in runs[2::2])
    spaces = [n for _, n in runs[2::2]]
    assert spaces[37] == 100 and spaces[75] == 500
    assert spaces[:37] == spaces[38:75]
    assert set(spaces[:37]) <= {25, 50}
    rows = ["".join(str(int(t == 50)) for t in gaps)
            for gaps in (spaces[:37], spaces[38:75])]
    assert rows[0] == rows[1]
    bits = rows[0]
    padded = int(bits[:31], 2) * 2
    check = sum(int(d, 16) for d in f"{padded:08x}") & 63
    if int(bits[31:], 2) != check:
        return rows, []
    temp = int(bits[12:24], 2) - 4096 * int(bits[12])
    rh = int(bits[24:31], 2)
    return rows, [reading(int(bits[:8], 2), 1-int(bits[8]), int(bits[9]),
                          1+int(bits[10:12], 2), temp/10, {10: 0, 110: 100}.get(rh, rh))]


class TestSensor(unittest.TestCase):
    def test_seeds_and_program_changes(self):
        values = []
        for i in itertools.count():
            digest = hashlib.sha256(f"5:gt_wt_02:{i}".encode()).digest()
            value = 1 + int.from_bytes(digest, "big") % 63
            if value not in values:
                values.append(value)
            if len(values) == 3:
                break
        self.assertEqual(tuple(values), IDS)
        correct = driver._programs()
        for fault, target, address in (("tx", "compose", 10), ("rx", "report", 4)):
            altered = driver._programs(fault)
            differences = [(name, i) for name, p in correct.items()
                           for i, (a, b) in enumerate(zip(p.instructions,
                               altered[name].instructions, strict=True)) if a != b]
            self.assertEqual(differences, [(target, address)])

    def test_send(self):
        for value, mic in zip(IDS, CHECKS):
            for wrong in (False, True):
                with self.subTest(value=value, wrong=wrong):
                    sim = driver.send(value, wrong)
                    rows, decoded = inspect_tx(sim)
                    self.assertEqual(rows, [row(value)[:31] + f"{mic-int(wrong):06b}"] * 2)
                    self.assertEqual(decoded == [reading(value)], not wrong)
                    if wrong:
                        self.assertEqual(decoded, [])
                    print("TX", value, wrong, sim.out.index(1), len(sim.out), rows, decoded)

    def test_receive(self):
        for value in IDS:
            samples = burst(row(value), row(value))
            for wrong in (False, True):
                with self.subTest(value=value, wrong=wrong):
                    decoded = capture(samples, wrong)
                    self.assertEqual(decoded == [reading(value)], not wrong)
                    self.assertEqual(decoded, [reading(value, battery_ok=int(not wrong))])
                    print("RX", value, wrong, len(samples), decoded)

    def test_prefix_first_success_repeats_and_drain(self):
        a = row(255, 1, 1, 2, -200, 10)
        b = row(0, 0, 1, 0, 600, 110)
        c = row(164, 0, 0, 2, 0, 90)
        samples = ([0] * 19 + burst("11" + a, b, jitter=True)
                   + burst(row(2, damage=True), "00" + b, a)
                   + burst(c, c) + burst(c, c, tail=0))
        event = reading(164, 1, 0, 3, 0.0, 90)
        self.assertEqual(capture(samples), [reading(255, 0, 1, 3, -20.0, 0),
                                           reading(0, 1, 1, 1, 60.0, 100), event, event])

    def test_gap_decisions(self):
        # Both sides of the midpoint, gap and reset thresholds.
        # Keep 16-clock marks, place rises just inside each interval.
        bits = row(3, temp=599, rh=89)
        def recording(widths):
            return [level for symbol in bits + "|" + bits + "."
                    for level in [1]*16 + [0]*widths[symbol]]
        edge = recording({"0": 119, "1": 120, "|": 256, ".": 384})
        far = recording({"0": 80, "1": 255, "|": 383, ".": 1600})
        self.assertEqual(capture(edge + far), [reading(3, temperature=59.9, rh=89)]*2)

    def test_bad_rows_and_singleton(self):
        good = row(17, temp=511, rh=20)
        bad = row(17, damage=True)
        samples = (burst(good) + burst(bad, bad) + burst("0"*37, "0"*37)
                   + burst(good[:-1], "1"+good, "000"+good)
                   + burst(row(4, ch=3), row(5, temp=-201), row(6, temp=601),
                           row(7, temp=-257), row(8, temp=640), row(9, rh=19),
                           row(10, rh=91), row(11, rh=111), good))
        self.assertEqual(capture(samples), [reading(17, temperature=51.1, rh=20)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
