"""Tie the four Ethernet pin checks to the netlists in the timing reports."""
import hashlib
import json
import unittest
from collections import Counter

from compare_replay import summary
from prepare import HERE
from routed import SPEC


def read(name):
    return json.loads((HERE / (name + ".json")).read_bytes())


class FrameResults(unittest.TestCase):
    def test_same_source(self):
        item = read("combined/frame-results")
        self.assertEqual(item["source"], SPEC["source"])
        self.assertEqual(item["staged_tree"], SPEC["staged_tree"])
        self.assertEqual(item["binary_sha256"], read("combined/checks")["binary_sha256"])
        files = ("long_pins", "long_frame", "reuse_clock", "reuse_clock_pins",
                 "edge_cases", "edge_pins", "edge_bounds")
        self.assertEqual(item["files_sha256"], {
            f"{name}.py": hashlib.sha256((HERE / "combined" / f"{name}.py").read_bytes()).hexdigest()
            for name in files
        })

    def test_replay_and_gates(self):
        item = read("combined/frame-results")
        cases = {
            "long": ("long_frame.py::test_receive_and_rearm", 366363),
            "edge": ("edge_cases.py::test_step", 84476),
            "reuse": ("reuse_clock.py::test_same_clock", 249582),
        }
        self.assertEqual(set(item["cases"]), set(cases))
        passed = []
        for kind, (name, clocks) in cases.items():
            result = item["cases"][kind]
            self.assertEqual(result["replay"], summary(Counter({(name, 1, clocks): 1})))
            self.assertTrue(all(t > 1e6 for t in result["rtl_ns"].values()))
            passed.extend(result["rtl_ns"])
        self.assertCountEqual(passed, [
            "test_ethernet_store_chip.full_size_ethernet_frame_into_the_store",
            "long_pins.recover_and_fill_store",
            "reuse_clock_pins.change_protocols",
            "edge_pins.phase_step",
        ])
        self.assertEqual(item["routed"], [
            dict(request=q, nl_sha256=read(f"results/routed-{q}")["nl_sha256"], passed=sorted(passed))
            for q in (40, 47, 48)
        ])


if __name__ == "__main__":
    unittest.main()
