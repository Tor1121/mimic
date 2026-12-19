"""One complete build cannot stand in for the other two placements."""
import json
import unittest

from corners import FAST, SLOW, TYP
from prepare import HERE
from scorecard import blockers, check_identity, costs, margins


def read(name):
    return json.loads((HERE / name).read_bytes())


class GuideResults(unittest.TestCase):
    def test_only_the_first_layout_cleared_every_check(self):
        rows = read("combined/guide-results.json")
        self.assertEqual(len(rows), 3)
        self.assertIsNone(margins(rows))
        for req, row in zip((40, 47, 48), rows):
            check_identity(row, "guided", req)
        first, middle, last = rows
        self.assertFalse(blockers(first))
        self.assertIn("timing reports", blockers(dict(first, corners={})))
        self.assertEqual(costs(first, read("results/base-40.json")),
                         dict(cells=1121, area_um2=12245, macro_um2=0, wire_um=127645))
        self.assertLess(first["probe"]["setup_ns"], 0)
        self.assertLess(first["probe"]["hold_ns"], 0.15)
        self.assertEqual(first["repairs"]["nets"], first["cells"] - first["probe"]["cells"])
        self.assertEqual(first["nl_sha256"], first["routed_netlist_at_ir_sha256"])
        corners = first["corners"]
        self.assertEqual(first["setup_ns"], min(corners[k]["setup_ns"] for k in (FAST, TYP, SLOW)))
        self.assertEqual(first["hold_ns"], min(corners[k]["hold_ns"] for k in (FAST, TYP, SLOW)))
        self.assertEqual(first["checks"]["magic_inside"], 115236)
        self.assertEqual(middle["probe"], read("combined/memory-pin.json")["before_repair"])
        self.assertEqual(middle["stopped_at"], "Mimic.SplitLongNets")
        self.assertEqual(last["stopped_at"], "OpenROAD.DetailedRouting")
        self.assertNotIn("probe", last)
        for failed in (middle, last):
            self.assertIn("complete GDS build", blockers(failed))
            for key in ("setup_ns", "hold_ns", "VPWR_mV", "VGND_mV"):
                self.assertNotIn(key, failed)


if __name__ == "__main__":
    unittest.main()
