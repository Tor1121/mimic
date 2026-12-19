"""A failed placement may only stand for the other densities if its inputs match."""
import json
from unittest import TestCase
from unittest.mock import patch

from congestion import congestion, shared
from prepare import HERE, TRIALS


class Congestion(TestCase):
    def test_use_final_table_and_verify_overflow(self):
        report = """Final congestion report:
Metal1 0 0 0.00% 0 / 0 / 0
Metal2 2 2 100.00% 0 / 0 / 0
Metal3 10 11 110.00% 3 / 0 / 3
Metal4 5 2 40.00% 0 / 0 / 0
Total 17 15 88.24% 3 / 0 / 3
"""
        layers = congestion("Final congestion report:\nunfinished\n" + report)
        self.assertEqual(layers["Metal3"], dict(resource=10, demand=11, overflow=3))
        with self.assertRaisesRegex(ValueError, "overflow"):
            congestion(report.rstrip()[:-1] + "1")

    def test_no_sharing_between_different_databases(self):
        def fake(request):
            return dict(request=request, before_repair_sha256={"odb": str(request)})
        with patch("congestion.placement", side_effect=fake):
            with self.assertRaisesRegex(ValueError, "differ"):
                shared([40, 47, 48])
            with self.assertRaisesRegex(ValueError, "40%"):
                shared([40, 40, 40])

    def test_fifth_cannot_claim_signoff(self):
        trial = json.loads((HERE / "failed/fifth-placement.json").read_text())
        self.assertEqual(trial["src"], TRIALS["fifth"]["source"])
        self.assertEqual(trial["scope"], "global_route_only")
        self.assertEqual(trial["requests"], [40, 47, 48])
        self.assertGreater(trial["initial"], max(trial["requests"]))
        self.assertNotEqual(trial["exit_code_40"], 0)
        self.assertEqual(set(trial["before_repair_sha256"]), {"nl", "pnl", "odb", "def", "sdc"})
        self.assertEqual(trial["last_optimization_started"], len(trial["violations_by_iteration"]))
        self.assertGreater(min(trial["violations_by_iteration"]), 0)
        layer = trial["layers"]["Metal3"]
        self.assertGreater(layer["demand"], layer["resource"])
        self.assertTrue(all(trial["grid_connected"].values()))
        self.assertEqual(trial["grid"], 0)
        self.assertFalse({"setup_ns", "hold_ns", "wire_um", "gds_sha256"} & trial.keys())
