"""Reject a late or wrong reply even when its byte count and selector are right."""
import unittest

from bus_oracle import expected, check, SLOT


class TestReply(unittest.TestCase):
    def test_fifth_edge_counts_from_the_first_edge_sampling_the_address(self):
        self.assertEqual(expected("two", 0, 42, 1, 3, 0, 0), [0]*4 + [7]*2 + [0]*18)
        self.assertEqual(expected("two", 0, 87, 3, 0, 2, 0), [0]*4 + [10]*3 + [0]*17)
        self.assertEqual(expected("three", 0, 85, 1, 0, 2, 0), [0]*6 + [10]*7 + [0]*11)
        self.assertTrue(all(expected("two", q, 63, 4, 2, 1, 0) == [0]*SLOT for q in range(24)))

    def test_a_single_sampler_can_miss(self):
        for start in range(3):
            for width in (1, 2, 3, 8):
                replies = [expected("poll", q, 85, width, 3, 2, start) for q in range(24)]
                self.assertEqual(sum(any(s) for s in replies), min(24, 8*width))
                self.assertEqual({s.index(10)+1 for s in replies if any(s)}, set(range(7, 7+min(3, width))))

    def test_discard_wrong_traces(self):
        good = expected("two", 1, 85, 3, 3, 2, 0)
        check(good, good)
        for bad in (good[:-1], [0] + good[:-1], good[1:]+[0], [9 if x else 0 for x in good],
                    [14 if x else 0 for x in good], [0]*SLOT, good[:-1]+[10]):
            with self.subTest(trace=bad), self.assertRaises(ValueError):
                check(good, bad)


if __name__ == "__main__":
    unittest.main()
