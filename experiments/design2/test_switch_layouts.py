"""Check the published command stream, pin observations and both replays."""
from hashlib import sha256
import json
from pathlib import Path
import unittest

from candidate_a import switch_records


HERE = Path(__file__).resolve().parent


class SwitchLayouts(unittest.TestCase):
    def test_same_readbacks_before_and_after_routing(self):
        result = json.loads((HERE / "candidate_a/switch.json").read_bytes())
        rtl = result["rtl"]
        digest = rtl["commands_sha256"]
        self.assertRegex(digest, "^[a-f0-9]{64}$")
        switch_records.verify(rtl, "rtl", digest)
        self.assertEqual(set(result["gates"]), {"40", "47", "48"})
        for q, row in result["gates"].items():
            route = json.loads((HERE / f"reserve/combined/joined-{q}.json").read_bytes())
            switch_records.verify(row, route["nl_sha256"], digest)
            self.assertEqual(row, dict(rtl, nl=route["nl_sha256"], state=5534))

    def test_the_two_tests_have_different_timing(self):
        replay = json.loads((HERE / "candidate_a/switch.json").read_bytes())["replay"]
        transcript = (b"check_mid_frame.py::test_changes_during_the_payload\t1\t88496\tidentical\n"
                      b"check_saved_switch.py::test_recover_with_the_saved_bit\t1\t92528\tidentical\n")
        self.assertEqual(replay, dict(tests=2, clocks=88496 + 92528,
                                      replay_sha256=sha256(transcript).hexdigest()))


if __name__ == "__main__":
    unittest.main()
