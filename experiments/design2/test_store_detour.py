"""Compare the two full detailed routes at the same point, before adding diodes."""
import hashlib
import json
import unittest

from prepare import HERE


def read(filename):
    return json.loads((HERE / filename).read_bytes())


class WiderStore(unittest.TestCase):
    def setUp(self):
        self.original = read("failed/store-placement.json")
        self.new = read("timing/wires-storeroute-40.json")
        self.wires = self.new["first_route"]

    def test_same_cells_with_the_revised_guides(self):
        stages = read("timing/individual.json")
        self.assertEqual(self.new["scope"], "before_antenna_repair")
        self.assertEqual(self.new["trial"], "storeroute")
        self.assertEqual(self.new["src"], stages["storeroute"]["source"])
        self.assertEqual(self.new["before_repair_sha256"], self.original["before_repair_sha256"])
        counts = self.wires["violations_by_iteration"]
        self.assertEqual(counts[:16], [x[0] for x in read("timing/store-layers.json")["after"]])
        observed = dict(zip(self.wires["measured_iterations"], counts, strict=True))
        self.assertEqual(sorted(set(range(54)) - set(observed)), self.wires["skipped_iterations"])
        self.assertEqual(len(observed), 50)
        self.assertEqual([n for n in observed if observed[n] == 0], [53])
        self.assertEqual(observed[52], 4)
        self.assertEqual(self.wires["final_violations"], {})
        self.assertEqual(self.new["first_route_sha256"]["drc"], hashlib.sha256(b"").hexdigest())

    def test_routing_alone_does_not_clear_antenna_violations(self):
        old = self.original["before_antenna_repair"]
        self.assertEqual(old["violations_by_iteration"][-1], 2233)
        self.assertEqual(self.wires["wire_um"] - old["wire_um"], 3253)
        self.assertLessEqual(abs(sum(self.wires["by_layer_um"].values()) - self.wires["wire_um"]), 1)
        self.assertEqual(self.wires["vias"] - old["vias"], 824)
        self.assertEqual(self.wires["antenna_pins"], 16)
        self.assertEqual(self.wires["antenna_nets"], self.new["diodes_inserted_after"])
        self.assertGreater(self.wires["antenna_nets"], 0)


if __name__ == "__main__":
    unittest.main()
