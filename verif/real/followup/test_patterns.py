"""Small generated wire cases from development-side timing, no capture files."""

import os
import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from play import run, archive
from score import actual


def packets(kind, spans, hz, baud=0):
    t = np.cumsum([0] + [length for value, length in spans])
    v = np.array([value for value, length in spans], dtype=np.uint8)
    config = (hz, [0], baud, False)
    if os.getenv("FIRST") or not Path(__file__).with_name("bench.py").exists():
        data = run(kind, config, t, v)
        return actual(kind, [int(line.split()[1]) for line in data.splitlines()[1:]])
    from bench import receive

    return receive(kind, config, t, v)


def spi(values, low, high, initial):
    spans = [(4 | initial, 80), (initial, 25)]
    for value in values:
        for shift in range(7, -1, -1):
            bit = value >> shift & 1
            spans += [(bit, low), (bit | 2, high)]
    return spans + [(0, 5), (4, 80)]


def uart(value, stop):
    return [(0, 8)] + [(value >> i & 1, 8) for i in range(8)] + [(1, stop)]


def i2c(value):
    spans = [(3, 40), (2, 10)]
    for shift in range(8, -1, -1):
        bit = (value >> shift) & 1
        spans += [(bit, 10), (bit | 2, 10)]
    return spans + [(0, 10), (2, 10), (3, 30)]


def pd_words(bad):
    # 1330 starts on a half-cell edge. First observed bit is one.
    import zlib

    data = bytes.fromhex("61115a900126")
    data += (zlib.crc32(data) ^ bad).to_bytes(4, "little")
    d, _ = archive("usb_power_delivery")
    symbols = [24, 24, 24, 17]
    for value in data:
        symbols.extend([d.CODES[value & 15], d.CODES[value >> 4]])
    bits = [1, 0] * 31 + [1] + [x >> i & 1 for x in symbols + [13] for i in range(5)]
    return [
        int("1" + "".join(map(str, bits[i : i + 31])), 2)
        for i in range(0, len(bits) + 1, 31)
    ]


class Patterns(unittest.TestCase):
    def test_uart_tail(self):
        # 1077 ends with seven ticks of stop and a host poll outstanding.
        self.assertEqual(packets("uart", [(1, 5)] + uart(10, 7), 921600, 115200), [10])

    def test_uart_synchronizer(self):
        # 1086, rounding to the 8x receiver clock shortens the final bit.
        self.assertEqual(packets("uart", [(1, 5)] + uart(10, 6), 921600, 115200), [10])

    def test_uart_start_low(self):
        # 1201 has no initial falling edge.
        self.assertEqual(
            packets("uart", [(0, 150), (1, 120)] + uart(82, 40), 921600, 115200), [82]
        )

    def test_spi_fast(self):
        # 841 has about eight chip ticks per clock.
        values = [96, 25, 98, 48]
        self.assertEqual(packets("spi", spi(values, 4, 4, 0), 40000000), values)

    def test_spi_partial_select(self):
        # 799 begins partway through a byte. Deselect without another
        # clock must discard the partial value before the next byte.
        spans = [(0, 10), (2, 10), (0, 24)] + spi([0x5A, 0x5A], 10, 10, 0)
        self.assertEqual(packets("spi", spans, 40000000), [0x5A, 0x5A])

    def test_spi_clock_already_high(self):
        # 126 and 939 begin with SCK high at selection.
        values = [3, 0, 0, 0, 255]
        self.assertEqual(packets("spi", spi(values, 10, 10, 2), 40000000), values)

    def test_i2c_mid_byte(self):
        # 231 starts with SDA already low, then gets a real START.
        spans = [(2, 10)] + i2c(320)[2:] + i2c(322)
        self.assertEqual(packets("i2c", spans, 40000000), ["S", 322])

    def test_i2c_simultaneous(self):
        # 282 has SDA falling on the SCL rising sample. There was no
        # high SCL before the change, so this is data, not a START.
        spans = i2c(324)
        spans[4] = (1, 10)
        self.assertEqual(packets("i2c", spans, 40000000), ["S", 324])

    def test_sensor(self):
        # 35, 972 us request and 30 us release before the response.
        data = bytes.fromhex("00dd01a987")
        spans = [(1, 100), (0, 972), (1, 30), (0, 80), (1, 81)]
        for byte in data:
            for shift in range(7, -1, -1):
                spans += [(0, 54), (1, 73 if byte >> shift & 1 else 26)]
        self.assertEqual(
            packets("am230x", spans + [(0, 50), (1, 1500)], 1000000),
            [(data.hex(), True)],
        )

    def test_caliper(self):
        # 79 sends one signed measurement, least significant bit first.
        spans = [(0, 30000)]
        for shift in range(24):
            bit = ((1 << 20) | 12345) >> shift & 1
            spans.extend([(bit, 180), (bit | 2, 100)])
        self.assertEqual(
            packets("caliper", spans + [(0, 30000)], 2000000), ["-123.45mm"]
        )

    def test_dmx_clipped_slot(self):
        # 189 starts 27 us before the tail of an incomplete low slot.
        # Ignore subsequent levels until a break and start code are seen.
        spans = [(0, 54), (1, 16)] + [(0, 72), (1, 16)] * 5
        spans += [(0, 380), (1, 42), (0, 72), (1, 16)] + uart(0x55, 24)
        self.assertEqual(packets("dmx512", spans, 2000000), [0x55])

    def test_pd_empty_timeout(self):
        # 1331 has an isolated boundary edge between packets. A single
        # marker contains no bits. Keep the CRC error on a real packet.
        words = [1] + pd_words(0) + [1] + pd_words(1)
        if os.getenv("FIRST") or not Path(__file__).with_name("bench.py").exists():
            got = actual("usb_power_delivery", words)
        else:
            from bench import pd_decode

            got = pd_decode(words)
        self.assertEqual(got, ["61115a900126", "ERR"])

    def test_pd_acquisition(self):
        if os.getenv("FIRST") or not Path(__file__).with_name("bench.py").exists():
            decode = lambda words: actual("usb_power_delivery", words)
        else:
            from bench import pd_decode as decode
        self.assertEqual(decode(pd_words(1)), ["ERR"])
        self.assertEqual(decode(pd_words(0)), ["61115a900126"])


if __name__ == "__main__":
    unittest.main()
