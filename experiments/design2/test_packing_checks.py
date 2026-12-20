"""All three opt-in controls are present when the queue tests run."""
import hashlib
import json
import unittest

from packing import SPEC
from prepare import HERE


def read(name):
    return json.loads((HERE / "combined" / (name + ".json")).read_bytes())


class PackingChecks(unittest.TestCase):
    def test_same_inputs(self):
        checks = read("packing-checks")
        for key in ("source", "staged_tree"):
            self.assertEqual(checks[key], SPEC[key])
        prior = read("recent")
        stream = prior["frozen"].copy()
        self.assertNotEqual(stream.pop("binary_sha256"), checks["binary_sha256"])
        self.assertEqual(checks["unchanged"], dict(stream, base=prior["base"]))
        self.assertEqual(checks["unchanged"]["differences"], 0)
        self.assertEqual([checks["replay"][k] for k in ("cases", "chips", "clocks")],
                         [51, 84, 977494])

    def test_storage_and_data_bits(self):
        checks = read("packing-checks")
        steps = checks["lockstep"]
        self.assertEqual(steps["ff"], steps["latch"])
        self.assertEqual({name: r["passed"] for name, r in steps["ff"].items()},
                         dict(original=15, contract=36, packed_rx=1, address_and_frame=1,
                              two_matches=1, mrx48=1, mrx_track=1))
        self.assertEqual(checks["queue_proofs"], [f"b{i}" for i in range(16)] + ["cover"])
        pins = checks["rtl"]
        self.assertEqual(pins["test"], "log_pins.log_while_replying")
        self.assertGreater(pins["time_ns"], 0)
        source = (HERE / "combined" / "log_pins.py").read_bytes()
        self.assertEqual(pins["test_sha256"], hashlib.sha256(source).hexdigest())


if __name__ == "__main__":
    unittest.main()
