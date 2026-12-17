"""Check that Classic measures this run and chooses its own repairs."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from repair import plan, settings


ROOT = Path(__file__).resolve().parents[2]


class IntegratedRepair(unittest.TestCase):
    def test_measure_before_routing(self):
        cfg = json.loads((ROOT / "src/config.json").read_text())
        self.assertEqual(cfg["meta"]["flow"], "Classic")
        steps = cfg["meta"]["substituting_steps"]
        self.assertEqual(steps["-OpenROAD.DetailedRouting"], "Project.RepairRouting")
        for step in ("OpenROAD.DetailedRouting", "OpenROAD.RCX", "OpenROAD.STAPostPNR",
                     "Checker.TrDRC", "Checker.DisconnectedPins"):
            self.assertNotIn(step, steps)
        for key in settings([]):
            self.assertNotIn(key, cfg)

    def test_report_selects_the_actual_net(self):
        # Feed two differently named signals through the same planning code.
        # No PDK is needed for the test. Only the external sizing run is stubbed.
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp)
            run = build / "runs/wokwi"
            sta = run / "09-openroad-stapostpnr"
            nl = run / "final/nl"
            length = run / "05-odb-reportwirelength"
            for path in (sta, nl, length):
                path.mkdir(parents=True)
            (length / "wire_lengths.csv").write_text("net,length_um\n")
            metrics = {"timing__hold_vio__count": 0}
            for corner in ("nom_fast", "nom_typ", "nom_slow"):
                folder = sta / corner
                folder.mkdir()
                (folder / "checks.rpt").write_text("max fanout\nu/X 8 9 (VIOLATED)\n")
                for rule in ("slew", "cap", "fanout"):
                    metrics[f"design__max_{rule}_violation__count__corner:{corner}"] = int(rule == "fanout")
            (sta / "state_out.json").write_text(json.dumps({"metrics": metrics}))
            for signal in ("first", "second"):
                (nl / "chip.nl.v").write_text(f"sg13cmos5l_buf_2 u (.A(in), .X({signal}));\n")
                with patch("strength.choose", return_value={}) as size, contextlib.redirect_stdout(io.StringIO()):
                    nets, sizes, delays = plan(build, strengthen=True, hold=True, follow=True)
                size.assert_called_once_with(build, follow=True)
                self.assertEqual(settings(nets, sizes, delays), settings([signal]))
