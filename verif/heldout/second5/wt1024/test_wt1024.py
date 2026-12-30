"""Run with pytest, or directly using the standard library alone."""
import hashlib
import itertools
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import driver
from mimic.sim import Sim


SEEDS = [(0, 3, "5a7a7bbfe4f4"), (4, 2, "5a7a7baff4f3"), (10, 1, "5a7a7b9fc4b3")]


def reading(device, ch, temp):
    return dict(model="WT0124-Pool", id=device, channel=ch,
                temperature_C=temp, mic="CHECKSUM")


def checked(payload):
    a, b, c, d = payload
    xor = a ^ b ^ c ^ d
    total = sum(payload)
    return payload + bytes([xor, (total + total // 256 + xor) % 256])


def bits(data):
    return "".join(f"{byte:08b}" for byte in data)


def waveform(row, prefix="1", jitter=False, last=2750):
    # Two copies. Only the second can have its trailing idle trimmed.
    samples = []
    for end in (2750, last):
        if prefix:
            samples += ([1]*37 + [0]*60) * (8 if prefix == "1" else 7)
            samples += [1]*(960 if prefix != "0" else 185) + [0]*497
        for i, bit in enumerate(row):
            high = 67 if bit == "1" else 184
            low = 79 if bit == "1" else 109
            if jitter:
                high += (17 * i + 11) % 31 - 15
                low += (23 * i + 5) % 37 - 18
            samples.extend([1] * high)
            samples.extend([0] * (end if i + 1 == len(row) else low))
    return samples


def listen(samples, wrong=False):
    # Only Sim calls this callback. Arm with idle, start on the next clock.
    stream = iter(())
    sim = Sim(pads=lambda: next(stream, 0))
    driver.arm(sim, wrong)
    before = len(sim.oe)
    stream = iter(samples)
    answer = driver.receive(sim, len(samples))
    assert not any(sim.oe)
    assert before == 787
    assert len(sim.oe) == before + len(samples) + 4096
    return answer


def measure(sim):
    assert not any(sim.inp)
    assert len(sim.out) == len(sim.inp) == len(sim.oe) == len(sim.pc)
    assert sim.oe == [0] * 461 + [1] * (len(sim.oe) - 461)
    assert sim.out == sim.line(0)
    runs = [(level, len(list(group))) for level, group in itertools.groupby(sim.line(0))]
    assert runs[:3] == [(0, 466), (1, 68), (0, 600)]
    assert len(runs) == 101
    row = ""
    for i, (mark, space) in enumerate(zip(runs[3::2], runs[4::2], strict=True)):
        assert mark in ((1, 68), (1, 185))
        assert space == (0, 5000 if i == 48 else 100)
        row += "1" if mark[1] == 68 else "0"
    assert row[-1] == "1"
    return int(row[:-1], 2).to_bytes(6, "big")


def interpret(data):
    # Test-side comparison only. Nothing here is imported by the driver.
    a, b, c, d = data[:4]
    if a >> 4 != 5 or d & 0xcf != 0x8f or checked(data[:4]) != data:
        return []
    device = ((a & 15) << 4) | (b & 15)
    temp = (((b & 15) << 8) + c - 0x990) / 10
    return [reading(device, (d >> 4) & 3, temp)]


class TestWT1024(unittest.TestCase):
    def test_seeds_and_program_delta(self):
        self.assertEqual(driver.TX_HZ, 100000)
        self.assertEqual(driver.RX_HZ, 100000)
        first = {}
        for i in range(11):
            digest = hashlib.sha256(f"5:wt1024:{i}".encode()).digest()
            first.setdefault(1 + int.from_bytes(digest, "big") % 3, i)
        self.assertEqual(list(first.items()), [(ch, i) for i, ch, _ in SEEDS])
        good, bad = driver._programs(False), driver._programs(True)
        changes = [(k, i, hex(a), hex(b)) for k in good for i, (a, b) in
                   enumerate(zip(good[k].instructions, bad[k].instructions, strict=True))
                   if a != b]
        self.assertEqual(changes, [("checks", 26, "0xa029", "0xa021")])

    def test_send(self):
        for _, ch, hexdata in SEEDS:
            expected = [reading(170, ch, 23.5)]
            for wrong in (False, True):
                with self.subTest(channel=ch, wrong=wrong):
                    sim = driver.send(ch, wrong)
                    data = measure(sim)
                    got = interpret(data)
                    print("TX", ch, wrong, len(sim.out), data.hex(), got, flush=True)
                    self.assertEqual(got == expected, not wrong)
                    intended = bytes.fromhex(hexdata)
                    self.assertEqual(data[:5], intended[:5])
                    self.assertEqual(data[5], intended[5] ^ (255 if wrong else 0))
                    self.assertEqual(got, [] if wrong else expected)

    def test_receive(self):
        # Different independent fields, including below zero and a leading-zero ID.
        for data, expected in [
                ("52895abf3e33", reading(41, 3, -5.4)),
                ("5feb08af1316", reading(251, 2, 37.6)),
                ("5019909f46df", reading(9, 1, 0.0))]:
            packet = bytes.fromhex(data)
            self.assertEqual(interpret(packet), [expected])
            samples = waveform(bits(packet) + "1", jitter=True)
            for wrong in (False, True):
                with self.subTest(data=data, wrong=wrong):
                    got = listen(samples, wrong)
                    print("RX", data, wrong, len(samples), got, flush=True)
                    self.assertEqual(got == [expected], not wrong)
                    self.assertEqual(got, [] if wrong else [expected])

    def test_repeats_and_drain(self):
        # 0x1ff + 1 crosses another byte boundary. Fold just once.
        a = bits(bytes.fromhex("5a7a7caff3f3")) + "1"
        b = bits(bytes.fromhex("52895abf3e33")) + "1"
        samples = [0] * 37 + waveform(a) * 2 + waveform(b, last=0)
        self.assertEqual(listen(samples), [reading(170, 2, 23.6)] * 2 +
                         [reading(41, 3, -5.4)])

    def test_errors_and_recovery(self):
        original = bytes.fromhex("5a7a7bbfe4f4")
        row = bits(original) + "1"
        samples = waveform(row, prefix="") + waveform(row, prefix="0")
        samples += waveform(row, prefix="11") + waveform(row[:-1] + "0")
        samples += waveform(row[:27]) + waveform(row[:43]) + waveform(row + "1")
        for index, mask in [(0, 16), (3, 64), (3, 1), (4, 1), (5, 1)]:
            damaged = bytearray(original)
            damaged[index] ^= mask
            if index < 4:
                damaged = checked(damaged[:4])  # valid checks, bad constant
            samples += waveform(bits(damaged) + "1")
        samples += waveform(row)
        self.assertEqual(listen(samples), [reading(170, 3, 23.5)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
