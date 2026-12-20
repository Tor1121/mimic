"""A new grid measurement must use the routed database and start without a count."""
import json
from pathlib import Path
import tempfile
import unittest

from reserve import grid


def dump(path, values):
    path.write_text(json.dumps(values))


class VerifyGrid(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)
        self.run = self.work / "runs/wokwi"
        sta = self.run / "14-openroad-stapostpnr"
        ir = self.run / "15-mimic-openroad-irdropreport"
        self.check = self.work / "grid/01-mimic-sramcheckpowergrid"
        for d in (sta, ir, self.check):
            d.mkdir(parents=True)
        earlier = {"metrics": {grid.COUNT: 0}}
        for kind in ("odb", "sdc"):
            path = sta / ("chip." + kind)
            path.write_text(kind)
            earlier[kind] = str(path)
            folder = self.run / "final" / kind
            folder.mkdir(parents=True)
            (folder / path.name).write_text(kind)
        dump(sta / "state_out.json", earlier)
        dump(ir / "state_in.json", earlier)
        dump(ir / "state_out.json", earlier)
        self.fresh = json.loads(grid.prepare(self.run, self.work / "inputs").read_text())
        self.assertEqual(self.fresh["metrics"], {})
        dump(self.check / "state_in.json", self.fresh)
        readings = {grid.COUNT: 0}
        lines = ["Using the SRAM check master"]
        for net in ("VPWR", "VGND"):
            readings[grid.COUNT + "__net:" + net] = 0
            lines.append(f"All shapes on net {net} are connected.")
            (self.check / f"{net}-grid-errors.rpt").write_text("\n")
        lines.append("Restored the foundry master")
        (self.check / "mimic-sramcheckpowergrid.log").write_text("\n".join(lines))
        dump(self.check / "state_out.json", dict(self.fresh, metrics=readings))

    def test_measured_both_nets(self):
        self.assertEqual(grid.check(self.run, self.check.parent)["grid"], 0)
        (self.check / "VGND-grid-errors.rpt").write_text("gap in a ground rail")
        with self.assertRaisesRegex(ValueError, "VGND"):
            grid.check(self.run, self.check.parent)

    def test_do_not_inherit_counts(self):
        self.fresh["metrics"] = {grid.COUNT: 0}
        dump(self.check / "state_in.json", self.fresh)
        with self.assertRaisesRegex(ValueError, "prior counts"):
            grid.check(self.run, self.check.parent)

    def test_do_not_check_another_database(self):
        Path(self.fresh["odb"]).write_text("a different database")
        with self.assertRaisesRegex(ValueError, "routed views"):
            grid.check(self.run, self.check.parent)
        (self.run / "final/odb/chip.odb").write_text("a different database")
        with self.assertRaisesRegex(ValueError, "timing input"):
            grid.prepare(self.run, self.work / "retry")


if __name__ == "__main__":
    unittest.main()
