"""Run with pytest, or directly with unittest. Fixtures are built here."""
import hashlib
import itertools
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import driver
from mimic.sim import Sim

SEEDS = (18, 62, 9)


def reading(sensor, tenths=250, rh=50, battery=96, key=1):
    fields = dict(model="WL-TH6R", id=sensor, temperature_C=tenths/10,
                  humidity=rh, battery_pct=battery, cycle=min(key & 127, 64),
                  mic="CHECKSUM")
    if key & 128:
        fields["pairing"] = 1
    if battery < 20:
        fields["battery_ok"] = 0
    return fields


def packet(sensor, tenths=250, rh=50, battery=96, key=1):
    clear = (sensor.to_bytes(3, "big") + tenths.to_bytes(2, "big", signed=True)
             + bytes([rh, battery]))
    check = 0xA5
    for b in clear + sum(clear).to_bytes(2, "big"):
        check ^= b
    return bytes(b ^ key for b in clear) + bytes([key, check])


def bits(data):
    return ''.join(f'{b:08b}' for b in data)


def pulses(rows):
    for i, row in enumerate(rows):
        for bit in row:
            yield (605, 365) if bit == '1' else (365, 605)
        yield 275, 50_000 if i + 1 == len(rows) else 3200


def profile(sensor):
    return ['01010101'] + [bits(packet(sensor))] * 5


def inspect_tx(sim):
    # Outside the driver. Use the entire line including released setup.
    wave = sim.line(0)
    lengths = [len(list(group)) for _, group in itertools.groupby(wave)]
    assert not wave[0] and not wave[-1]
    assert not any(sim.inp)
    assert sim.oe == [0]*445 + [1]*(len(wave)-445)
    assert all(o in (0, 1) for o in sim.out)
    assert lengths[0] == 461
    assert len(wave) == len(sim.pc) == len(sim.inp) == 85383
    # Check both raw clocks and separately rounded absolute edge times.
    edges = [round(t*1e6/driver.TX_HZ) for t in itertools.accumulate(lengths)]
    us = [b-a for a, b in zip(edges, edges[1:])]
    assert all(t == 5*n for t, n in zip(us, lengths[1:]))
    assert 1 <= len(us)//2 <= 1200 and all(1 <= t <= 100000 for t in us)
    return list(zip(us[::2], us[1::2]))


class TestSend(unittest.TestCase):
    def test_seeds(self):
        ids = []
        for i in itertools.count():
            message = f'5:shenzhen_wale_wl_th6r:{i}'.encode()
            v = int.from_bytes(hashlib.sha256(message).digest(), 'big') % 63 + 1
            if v not in ids:
                ids.append(v)
            if len(ids) == 3:
                break
        self.assertEqual(tuple(ids), SEEDS)

    def test_payloads(self):
        self.assertEqual([packet(v).hex() for v in SEEDS], [
            "01011301fb33610180", "01013f01fb336101f8", "01010801fb33610190"
        ])

    def test_signal(self):
        for sensor in SEEDS:
            expected = list(pulses(profile(sensor)))
            for bad in (False, True):
                with self.subTest(sensor=sensor, wrong=bad):
                    actual = inspect_tx(driver.send(sensor, wrong=bad))
                    self.assertEqual(actual == expected, not bad)
                    if bad:
                        damaged = profile(sensor)
                        for i in range(1, 6):
                            damaged[i] = damaged[i][:64] + '00000000'
                        self.assertEqual(actual, list(pulses(damaged)))


def listen(signal, bad=False):
    active = iter(())
    sim = Sim(pads=lambda: next(active, 0))
    driver.arm(sim, wrong=bad)
    start = len(sim.oe)
    active = iter(signal)
    result = driver.receive(sim, len(signal))
    assert not any(sim.oe)
    assert len(sim.oe) == start + len(signal) + driver.DRAIN
    return result


def samples(rows):
    s = bytearray()
    for mark, space in pulses(rows):
        s += b'\1' * (mark // 5)
        s += b'\0' * (space // 5)
    return s


class TestReceive(unittest.TestCase):
    def test_profiles(self):
        for sensor in SEEDS:
            signal = samples(profile(sensor))
            expected = [reading(sensor)]
            for bad in (False, True):
                with self.subTest(sensor=sensor, wrong=bad):
                    result = listen(signal, bad)
                    self.assertEqual(result == expected, not bad)
                    if bad:
                        self.assertEqual(result, [])

    def test_separate_bursts(self):
        cases = [(0xB94831, -200, 127, 19, 0xEF),
                 (0xB94831, -200, 127, 19, 0xEF),
                 (0xFF01AB, 600, 0, 20, 0x40),
                 (0x101, -1, 105, 0, 0x80),
                 (0, 0, 0, 0, 0)]
        signal = bytearray(915)
        for fields in cases:
            row = bits(packet(*fields))
            signal += samples(['01010101', row+'1', row+'0'])
        self.assertEqual(listen(signal), [reading(*f) for f in cases])

    def test_nonadjacent_and_damaged(self):
        fields = (0x1200BA, 382, 63, 42, 0xBD)
        row = bits(packet(*fields))
        others = [bits(packet(0x1300BA+i, 382, 63, 42, 0xBD)) for i in range(3)]
        signal = samples([row, *others, row])
        self.assertEqual(listen(signal), [reading(*fields)])

    def test_timing_and_drain(self):
        # Exercise both ends of each high window at different edge phases.
        # End at the last falling edge to require real work during drain.
        fields = (0xFEDCBA, -100, 89, 13, 0xC1)
        row = bits(packet(*fields))
        signal = bytearray()
        for i, (mark, space) in enumerate(pulses([row, row])):
            if mark != 275:
                mark += (-50, 50, 0, 50, -50)[i % 5]
                space += (-40, 15, 40)[i % 3]
            signal += b'\1' * (mark // 5)
            if space != 50000:
                signal += b'\0' * (space // 5)
        self.assertEqual(listen(signal), [reading(*fields)])

    def test_rejections(self):
        row = bits(packet(63))
        corrupt = row[:-1] + str(1-int(row[-1]))
        signal = samples([row, corrupt])
        for invalid in (row[:-1], row+'11', row+'10101010', corrupt,
                        bits(packet(34, 601)), bits(packet(34, -201)),
                        bits(packet(34, 222, 128)), bits(packet(34, -400))):
            signal += samples([invalid, invalid])
        self.assertEqual(listen(signal), [])


if __name__ == '__main__':
    unittest.main()
