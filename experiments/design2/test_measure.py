"""Never join a placement, a routed slack and a voltage drop from different builds."""
import json
from pathlib import Path
import tempfile
import unittest

from measure import KEYS, TYP, measurements


def save(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content))


class Extraction(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.run_dir = Path(work.name)
        self.config = dict(CLOCK_PERIOD=20.833333, OPENROAD_THREADS=5, DRT_OPT_ITERS=60,
                           DESIGN_NAME="example", PL_TARGET_DENSITY_PCT=40)
        save(self.run_dir / "resolved.json", self.config)
        self.place = self.run_dir / "27-openroad-globalplacement" / "openroad-globalplacement.log"
        save(self.place, "Placement target density: 0.47\n")
        route = {"metrics": {key: 0 for key in KEYS.values()}, "odb": "route.odb"}
        self.ir = self.run_dir / "59-mimic-openroad-irdropreport"
        save(self.run_dir / "58-openroad-stapostpnr" / "state_out.json", route)
        save(self.ir / "state_in.json", route)
        self.power = dict(route["metrics"])
        for net in ("VPWR", "VGND"):
            self.power[f"design_powergrid__drop__worst__net:{net}__corner:{TYP}"] = 0.0002
        save(self.ir / "state_out.json", {"metrics": self.power})
        save(self.ir / "irdrop.rpt", "All shapes on net VPWR are connected.\n")

    def test_read_actual_density_and_each_rail(self):
        row = measurements(self.run_dir)
        self.assertEqual((row["request"], row["initial"]), (40, 47))
        self.assertEqual(row["VPWR_mV"], 0.2)
        self.assertTrue(row["VPWR_connected"])
        self.assertFalse(row["VGND_connected"])

    def test_wrong_clock(self):
        save(self.run_dir / "resolved.json", dict(self.config, CLOCK_PERIOD=25))
        with self.assertRaisesRegex(ValueError, "48 MHz"):
            measurements(self.run_dir)

    def test_same_numbers_on_a_different_database(self):
        before = json.loads((self.ir / "state_in.json").read_text())
        before["odb"] = "earlier.odb"
        save(self.ir / "state_in.json", before)
        with self.assertRaisesRegex(ValueError, "IR step"):
            measurements(self.run_dir)

    def test_layout_changes_during_ir(self):
        self.power[KEYS["wire_um"]] += 1
        save(self.ir / "state_out.json", {"metrics": self.power})
        with self.assertRaisesRegex(ValueError, "different routes"):
            measurements(self.run_dir)

    def test_resumed_density(self):
        prefix = self.run_dir / "prefix"
        save(prefix / "resolved.json", dict(self.config, PL_TARGET_DENSITY_PCT=48))
        with self.assertRaisesRegex(ValueError, "PL_TARGET_DENSITY_PCT"):
            measurements(self.run_dir, placement_run=prefix)
        save(prefix / "resolved.json", self.config)
        log = prefix / self.place.relative_to(self.run_dir)
        log.parent.mkdir()
        self.place.rename(log)
        self.assertEqual(measurements(self.run_dir, placement_run=prefix)["initial"], 47)


if __name__ == "__main__":
    unittest.main()
