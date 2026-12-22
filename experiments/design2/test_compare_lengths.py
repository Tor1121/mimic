"""A single shifted bit, changed verdict, missing frame or missed replay invalidates a sweep."""
from hashlib import sha256
import unittest

from candidate_a import compare, lengths


def pair(size):
    data = lengths.frame(size)
    return lengths.encode(lengths.bad_frame(data), False) + lengths.encode(data, True)


class Comparison(unittest.TestCase):
    def test_every_pair_counts_body_and_fcs(self):
        count = 1518 - 64 + 1
        pairs = b"".join(map(pair, range(64, 1519)))
        self.assertEqual(compare.audit(pairs, pairs), {
            "lengths": count, "first": 64, "last": 1518,
            "received_bytes": (64 + 1518)*count, "accepted": count,
            "rejected": count, "flipped_data": 727, "flipped_fcs": 728,
            "sha256": sha256(pairs).hexdigest()})

    def test_bad_evidence_on_either_or_both_chips(self):
        a = pair(64)
        b = pair(65)
        for corrupted in (a+b+b, b+a, a, a+b[:-1], b+a[:-2], a+a):
            with self.subTest(count=len(corrupted)), self.assertRaises(ValueError):
                compare.audit(corrupted, corrupted, 64, 65)
        for index in range(len(a+b)):
            data = bytearray(a+b)
            data[index] ^= 1 << (index % 8)
            for left, right in [(data, a+b), (a+b, data), (data, data)]:
                with self.subTest(index=index), self.assertRaises(ValueError):
                    compare.audit(left, right, 64, 65)
        first = lengths.frame(64)
        # The original followed by another valid frame is not a recovery.
        fake = lengths.encode(first, False) + lengths.encode(first, True)
        with self.assertRaises(ValueError):
            compare.audit(fake, fake, 64, 64)

    def test_every_simulation_must_match_the_recorder(self):
        tests = ["check_lengths.py::test_each_length[64]", "check_lengths.py::test_each_length[65]"]
        rows = "".join(f"lab/{case}\t1\t{n}\tidentical\n" for case, n in zip(tests, [52, 62]))
        text = "replayed on the Verilog: 2 tests, 2 chips, 114 clocks\n2 passed in 2.14s\n"
        self.assertEqual(compare.replay(rows, text, tests)["clocks"], 114)
        for bad in ("", rows + rows, rows.replace("64", "65"), rows.replace("52", "25"),
                    rows.replace("identical", "timeout"), rows.replace("\t1\t", "\t0\t")):
            with self.subTest(rows=bad), self.assertRaises(ValueError):
                compare.replay(bad, text, tests)
        for bad in ("", text.replace("2 passed", "2 passed, 1 failed"), text.replace("114", "141")):
            with self.subTest(log=bad), self.assertRaises(ValueError):
                compare.replay(rows, bad, tests)


if __name__ == "__main__":
    unittest.main()
