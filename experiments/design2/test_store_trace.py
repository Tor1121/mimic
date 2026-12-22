"""Sensitivity of the decoder for the unknown bit after the last SPI sample."""
import unittest

from startup import decode


def trace():
    yield "h 0 000000001"
    yield "o 0 " + "0" * 24
    yield "r 1 " + "0" * 18
    sent = 0x1c << 32
    for bit in range(40):
        t = 3 * bit + 2
        mosi = sent >> (39 - bit) & 1
        yield f"h {t} 100000{mosi}00"
        # SPI sends the low byte first. Expect the flag at bit 14.
        yield f"o {t+1} 0000{int(bit == 17)}" + "0" * 19
        yield f"h {t+2} 100000{mosi}10"
    yield "h 122 100000000"
    yield "o 123 0000x" + "0" * 19
    yield "h 124 100000001"
    yield "r 125 " + "0" * 18
    yield "o 126 " + "0" * 24


class StoreTrace(unittest.TestCase):
    def test_between_samples(self):
        self.assertEqual(decode.locate(trace()), dict(
            transfers=1, samples=40, transfer=1, last_sample_ps=121,
            reply=0x4000, first_unknown=1, start_ps=123, known_again=2, end_ps=126))

    def test_failures(self):
        lines = list(trace())
        for old, new in (("h 124 100000001", "h 124 100000010"),
                         ("r 125 0", "r 125 z"), ("o 123 0", "o 123 x"),
                         ("o 123 0000x", "o 123 00001"), ("o 126 00000", "o 126 0000x")):
            with self.subTest(new=new), self.assertRaises(ValueError):
                decode.locate(line.replace(old, new) for line in lines)


if __name__ == "__main__":
    unittest.main()
