"""A single incorrect frame, pointer refresh, total or replay must fail."""
import unittest

from candidate_a import live_store as audit


class Reuse(unittest.TestCase):
    def test_both_windows_get_all_lengths_and_extreme_transitions(self):
        cases = list(audit.order())
        self.assertEqual(len(cases), 2910)
        self.assertEqual(cases[:6], [(64, 1), (64, 2), (1518, 1), (1518, 2), (65, 1), (65, 2)])
        self.assertEqual(cases[-1], (791, 2))
        self.assertEqual(sorted(cases), [(n, mode) for n in range(64, 1519) for mode in (1, 2)])

    def test_every_word_and_verdict(self):
        cases = [(65, 1), (1518, 2), (64, 1)]
        # One automatic refresh when the old pointer is overwritten,
        # except after the long packet when the old pointer is 759.
        log = "1 34 35\n2 34 35\n3 761 761\n4 761 761\n5 34 33\n6 34 34\n"
        data = b"".join(audit.pair(n) for n, _ in cases)
        stats = audit.verify(cases, data, log)
        self.assertEqual(stats["refreshes"], 5)
        self.assertEqual(stats["writes"], 1658)
        self.assertEqual(stats["reads"], 1659)
        for broken in [log.replace("35", "34"), log.replace("761 761", "760 761"),
                       log[:log.index("6 ")], log + log, log.replace("33", "34")]:
            with self.subTest(lines=broken), self.assertRaises(ValueError):
                audit.verify(cases, data, broken)
        for broken in [data[:-1], data + data, bytes([data[0] ^ 1])+data[1:],
                       data[:2]+b"\1"+data[3:], data[:30]+bytes([data[30] ^ 1])+data[31:]]:
            with self.assertRaises(ValueError):
                audit.verify(cases, broken, log)


if __name__ == "__main__":
    unittest.main()
