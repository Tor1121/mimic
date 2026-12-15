"""The timing sweep must reproduce the flow before it can try a new period."""

import contextlib
import gzip
from io import StringIO
import json
from pathlib import Path
from subprocess import CompletedProcess
import tempfile
import unittest
from unittest.mock import patch

import reclock


class Reclock(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.build = Path(temp.name)
        root = self.build / "runs/wokwi"
        self.stage = root / "57-openroad-stapostpnr"
        self.sdc = ("create_clock -name clk -period 25.0000 [get_ports clk]\n"
                    "set_input_delay 5.0000 -clock clk [get_ports A]\n"
                    "set_clock_uncertainty 0.2500 clk\n")
        metrics = {}
        for corner in ["nom_fast", "nom_slow", "nom_typ"]:
            folder = self.stage / corner
            folder.mkdir(parents=True)
            (folder / "resolved.sdc").write_text(self.sdc)
            metrics[f"timing__setup__ws__corner:{corner}"] = 0.75
            metrics[f"timing__hold__ws__corner:{corner}"] = 0.125
        (self.stage / "state_out.json").write_text(json.dumps({"metrics": metrics}))
        (root / "final/nl").mkdir(parents=True)
        (root / "final/nl/chip.nl.v").touch()
        (root / "final/spef/nom").mkdir(parents=True)
        with gzip.open(root / "final/spef/nom/chip.spef.gz", "wb") as f:
            f.write(b"extracted")

    def check(self, timing):
        with patch.object(reclock, "timing", timing), contextlib.redirect_stdout(StringIO()):
            return reclock.check(self.build, [50])

    def test_only_period_changes(self):
        seen = []

        def timing(netlist, spef, corner, sdc):
            self.assertEqual(spef.read_bytes(), b"extracted")
            seen.append((corner.name, sdc.read_text()))
            return 0.75, 0.125, False

        self.assertTrue(self.check(timing))
        self.assertEqual(len(seen), 6)
        self.assertEqual(len(set(seen)), 6)
        self.assertEqual([text for _, text in seen],
                         [self.sdc, self.sdc.replace("25.0000", "20.00000000")] * 3)
        for path in self.stage.glob("nom_*/resolved.sdc"):
            self.assertEqual(path.read_text(), self.sdc)

    def test_mismatched_reference_stops_sweep(self):
        with self.assertRaisesRegex(ValueError, "hold"):
            self.check(lambda *args: (0.75, 0.06, False))

    def test_gate_or_pulse_failure_outranks_positive_slack(self):
        folder = self.stage / "nom_fast"
        log = ("+ set_cmd_units -time ns\n+ define_corners nom_fast\n"
               "+ read_liberty a\n+ read_liberty b\n+ read_liberty c\n")
        with gzip.open(folder / "sta.log.gz", "wt") as f:
            f.write(log)
        report = "worst slack max 0.75\nworst slack min 0.125\nclock gate (VIOLATED)\n"
        result = CompletedProcess(["sta"], 0, stdout=report)
        with patch.object(reclock.subprocess, "run", return_value=result):
            answer = reclock.timing(Path("chip.nl.v"), "chip.spef", folder, "trial.sdc")
        self.assertEqual(answer, (0.75, 0.125, True))
        self.assertFalse(self.check(lambda *args: answer))

    def test_negative_setup_at_only_one_corner_fails(self):
        def timing(netlist, spef, corner, sdc):
            if sdc.read_text() != self.sdc and corner.name == "nom_slow":
                return -0.02, 0.125, True
            return 0.75, 0.125, False

        self.assertFalse(self.check(timing))


if __name__ == "__main__":
    unittest.main()
