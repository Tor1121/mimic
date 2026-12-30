"""Pytest-discoverable tests. Also runnable with stdlib unittest offline."""
import hashlib
import itertools
import unittest

from mimic.sim import Sim
from driver import DRAIN, RX_HZ, TX_HZ, arm, receive, send


def lsb(value, width):
    return f"{value & ((1 << width) - 1):0{width}b}"[::-1]


def check_bits(body):
    total = sum(int(body[i:i + 4][::-1], 2) for i in range(0, 32, 4))
    rain = body[9:16] == "1101100"
    return lsb(total + 7 if rain else 15 - total, 4)


def thermal(ident, tenths=213, humidity=47, battery=0, button=0):
    tens, units = divmod(humidity, 10)
    body = (lsb(ident, 8) + f"{battery}00{button}" + lsb(tenths, 12)
            + lsb(tens * 16 + units, 8))
    return body + check_bits(body)


def weather(ident, contents, battery=0):
    body = lsb(ident, 8) + f"{battery}110" + contents
    return body + check_bits(body)


def check_tx(sim, expected_id):
    """Compare the complete line and enable, returning a reading or rejection."""
    runs = [(level, len(list(group))) for level, group in itertools.groupby(sim.line(0))]
    assert not any(sim.inp) and not any(v & ~1 for v in sim.out + sim.oe)
    assert runs[0][0] == 0 and runs[0][1] > 0
    assert len(runs) == 1 + 2 * 297
    enabled = sim.oe.index(1)
    assert 0 < enabled < runs[0][1]
    assert sim.oe == [0] * enabled + [1] * (len(sim.out) - enabled)
    assert sim.line(0) == sim.out
    gaps = []
    for i in range(1, len(runs), 2):
        mark, space = runs[i:i+2]
        assert mark == (1, TX_HZ * 500 // 1_000_000)
        assert space[0] == 0
        us, remainder = divmod(space[1] * 1_000_000, TX_HZ)
        assert not remainder and 0 < us <= 100000
        gaps.append(us)
    assert gaps.pop() == 50000
    rows = []
    for i in range(0, len(gaps), 37):
        assert gaps[i] == 9000
        rows.append("".join({2000: "0", 4000: "1"}[v] for v in gaps[i + 1:i + 37]))
    assert len(rows) == 8 and len(set(rows)) == 1
    row = rows[0]
    assert len(row) == 36
    assert row[:32] == thermal(expected_id)[:32]
    assert int(row[:8], 2) and int(row[8:16], 2)
    assert row[9:11] == "00"
    print("TX", expected_id, "clocks", len(sim.out), "enable", enabled, "first high",
          runs[0][1], "wire", row)
    if row[32:] != check_bits(row[:32]):
        return []
    hum = int(row[24:32][::-1], 2)
    t = int(row[12:24][::-1], 2) - 4096 * int(row[23])
    return [dict(model="AlectoV1-Temperature", id=int(row[0:8][::-1], 2),
                 channel=int(row[4:6], 2), battery_ok=1-int(row[8]), button=int(row[11]),
                 temperature_C=t/10, humidity=10*(hum >> 4)+(hum & 15), mic="CHECKSUM")]


def recording(rows, jitter=0, idle=50000):
    """Construct only synthetic PPM, outside the driver."""
    levels = []
    marks = 0

    def pulse(space):
        nonlocal marks
        shift = (marks % 3 - 1) * jitter
        levels.extend([1] * round((500 - shift / 4) * RX_HZ / 1e6))
        levels.extend([0] * round((space + shift) * RX_HZ / 1e6))
        marks += 1

    for row in rows:
        pulse(9000)
        for bit in row:
            pulse(4000 if bit == "1" else 2000)
    pulse(idle)
    return levels


def read_air(data, wrong=False):
    samples = iter(())
    sim = Sim(pads=lambda: next(samples, 0))
    arm(sim, wrong)
    setup = len(sim.out)
    samples = iter(data)
    got = receive(sim, len(data))
    assert not any(sim.oe)
    assert sim.inp[setup:] == data + [0] * DRAIN
    assert len(sim.out) == setup + len(data) + DRAIN
    print("RX", wrong, setup, len(data), DRAIN, got)
    return got


TEMP = dict(model="AlectoV1-Temperature", id=174, channel=1, battery_ok=0, button=1,
            temperature_C=-6.7, humidity=58, mic="CHECKSUM")
RAIN = dict(model="AlectoV1-Rain", id=81, channel=2, battery_ok=0, button=0,
            rain_mm=3086.25, mic="CHECKSUM")
WIND = dict(model="AlectoV1-Wind", id=109, channel=1, battery_ok=1, button=0,
            wind_avg_m_s=4.6, wind_max_m_s=9.8, wind_dir_deg=301, mic="CHECKSUM")
T = thermal(174, -67, 58, 1, 1)
R = weather(81, "1100" + lsb(12345, 16), 1)
S = weather(109, "1000" + "0"*8 + lsb(23, 8))
D = weather(109, "111" + lsb(301, 9) + lsb(49, 8))


class TestAlecto(unittest.TestCase):
    def test_send(self):
        values = []
        for i in range(4):
            digest = hashlib.sha256(f"5:alectov1:{i}".encode()).digest()
            ident = int.from_bytes(digest, "big") % 63 + 1
            if ident not in values:
                values.append(ident)
        self.assertEqual(values, [16, 39, 63])
        for ident, channel in zip(values, [2, 1, 3]):
            expected = [dict(model="AlectoV1-Temperature", id=ident, channel=channel,
                             temperature_C=21.3, humidity=47, battery_ok=1,
                             button=0, mic="CHECKSUM")]
            for fault in (False, True):
                with self.subTest(ident=ident, fault=fault):
                    observed = check_tx(send(ident, fault), ident)
                    self.assertEqual(observed, [] if fault else expected)

    def test_receive(self):
        for rows, message in (([T]*8, TEMP), ([R]*8, RAIN), ([S]*4+[D]*4, WIND)):
            data = recording(rows)
            for fault in (False, True):
                with self.subTest(model=message["model"], fault=fault):
                    self.assertEqual(read_air(data, fault), [] if fault else [message])

    def test_order_and_direction_first(self):
        data = (recording([D]*4+[S]*4+[D]*4, 360) + recording([T]*8, 360)
                + recording([T]*8, 360, idle=0))
        self.assertEqual(read_air(data), [WIND, TEMP, TEMP])

    def test_thresholds(self):
        # Probe the inclusive last clock of each class and the first of
        # the next. Only the test bench creates or observes a waveform.
        expected = dict(TEMP, temperature_C=-204.8, humidity=99)
        bits = thermal(174, -2048, 99, 1, 1)
        data = []
        for ix in range(8):
            for gap in [225 if ix % 2 else 320] + [
                    (224 if ix % 2 else 97) if b == "1" else 96 for b in bits]:
                data += [1] * 16 + [0] * gap
        data += [1] * 16 + [0] * 321
        data += recording([R] * 8)
        self.assertEqual(read_air(data), [expected, RAIN])

    def test_screen_and_rearm(self):
        # Isolate the two sum checks, ID comparison, exact length, byte
        # guards, humidity limit, and recovery after a truncated burst.
        bad = T[:-1] + str(1 - int(T[-1]))
        blank = thermal(174, 16, 58)
        other = thermal(175, -67, 58, 1, 1)
        good = [T]*8
        cases = [[bad]+[T]*7, [T]*4+[bad]+[T]*3, [T]*5+[other]+[T]*2,
                 [T]*2+[T+"1"]+[T]*5, [T]*4+[blank]+[T]*3,
                 [thermal(0)]*8, [thermal(174, 213, 101)]*8, [T]*3,
                 [T, bad, bad, bad, T, bad, T, T], good]
        data = list(itertools.chain.from_iterable(map(recording, cases)))
        self.assertEqual(read_air(data), [TEMP, TEMP])


if __name__ == "__main__":
    unittest.main(verbosity=2)
