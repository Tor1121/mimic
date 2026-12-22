"""One missing replay or a one-clock change to the routed answer must fail the comparison."""
from copy import deepcopy
import unittest

from candidate_a import address_records as records


class EndpointEvidence(unittest.TestCase):
    def test_example_wire_hashes_depend_on_when_the_sampler_runs(self):
        phases = [records.reference("poll", i) for i in range(3)]
        self.assertEqual(len({h for h, _ in phases}), 3)
        for _, counts in phases:
            self.assertEqual(counts["requests"], 18432)
            self.assertEqual(counts["no_reply"], 17376)
            self.assertEqual(counts["endpoint_1_edge_5"], 576)
            self.assertEqual(sum(counts[f"endpoint_2_edge_{e}"] for e in range(7, 10)), 480)
        _, slow = records.reference("three", None)
        _, direct = records.reference("two", None)
        self.assertEqual(slow["endpoint_2_edge_7"], 576)
        self.assertEqual(direct["endpoint_2_edge_5"], 576)
        self.assertEqual(direct["no_reply"], 17280)
        self.assertEqual(slow["no_reply"], 17280)

    def test_replay_selection_and_accounting(self):
        rows = ["test_addresses\t0\t0\tidentical"]
        rows += [f"test_probe[{p}]\t1\t{n}\tidentical" for p, n in (("poll", 283), ("three", 379))]
        rows += [f"test_same_start_times[{p}]\t1\t{n}\tidentical" for p, n in (("poll", 442506), ("three", 442602))]
        def text(lines):
            return "".join("path/check_endpoints.py::" + l + "\n" for l in lines)
        self.assertEqual(records.replays(text(rows), False)["clocks"], 885770)
        for bad in (rows[:-1], rows + rows[:1], list(reversed(rows))):
            with self.assertRaises(ValueError):
                records.replays(text(bad), False)
        for wrong in (text(rows).replace("442506", "442505"), text(rows).replace("identical", "timeout"),
                      text(rows).replace("three", "two")):
            with self.assertRaises(ValueError):
                records.replays(wrong, False)
        with self.assertRaises(ValueError):
            records.replays(text(rows), True)

    def test_detect_changes_after_routing(self):
        old, _ = records.reference("two", None)
        good = {"program": "two", "waveform_sha256": old, "setup_sha256": "1"*64, "clocks": 475159}
        records.match(good, dict(good, nl="a"*64), "a"*64)
        for field, value in (("waveform_sha256", "2"*64), ("program", "three"), ("setup_sha256", old),
                             ("clocks", 475158), ("nl", "b"*64)):
            routed = dict(deepcopy(good), nl="a"*64)
            routed[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                records.match(good, routed, "a"*64)


if __name__ == "__main__":
    unittest.main()
