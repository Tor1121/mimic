"""Exercise the margin check with an otherwise passing probe report."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from minimum import choose_delays, short_paths
from test_short_inputs import BEFORE, SRAM


class Reserve(unittest.TestCase):
    def test_even_a_passing_probe_may_need_a_delay(self):
        with TemporaryDirectory() as tmp:
            build = Path(tmp)
            run = build / "runs/wokwi"
            sta = run / "01-openroad-stapostpnr"
            nl = run / "final/nl"
            nl.mkdir(parents=True)
            (nl / "chip.nl.v").write_text(BEFORE)
            metrics = {"timing__hold_vio__count": 0}
            for corner in ("nom_fast", "nom_typ", "nom_slow"):
                folder = sta / corner
                folder.mkdir(parents=True)
                (folder / "min.rpt").write_text("")
                metrics["timing__hold_vio__count__corner:" + corner] = 0
            state = sta / "state_out.json"
            state.write_text(json.dumps({"metrics": metrics}))
            fast = sta / "nom_fast/min.rpt"
            example = SRAM.splitlines()
            self.assertIn("slack (VIOLATED)", example[-1])
            def probe(slack):
                fast.write_text("\n".join(example[:-1]) + f"\n {slack} slack (MET)\n")
            probe(0.149)
            self.assertEqual(choose_delays(build), {})
            self.assertEqual(choose_delays(build, reserve=True), {"addr": ["hold25/A"]})
            probe(0.184)
            self.assertEqual(choose_delays(build, reserve=True), {"addr": ["hold25/A"]})
            probe(0.185)
            self.assertEqual(choose_delays(build, reserve=True), {})
            metrics["timing__hold_vio__count__corner:nom_fast"] = 1
            state.write_text(json.dumps({"metrics": metrics}))
            with self.assertRaisesRegex(ValueError, "failing endpoints"):
                choose_delays(build, reserve=True)

    def test_pad_only_the_last_single_load_delay_on_memory_enables(self):
        for signal in ("A_REN", "A_WEN", "A_MEN"):
            path = SRAM.replace("A_ADDR[3]", signal)
            self.assertEqual(list(short_paths(path)), [("hold25/A", True)])
            with self.assertRaises(ValueError):
                list(short_paths(path.replace(" 1 0.01", " 2 0.01")))
        for signal in ("A_CLK", "A_BM[0]", "A_ADDR", "A_REN[1]"):
            with self.assertRaises(ValueError):
                list(short_paths(SRAM.replace("A_ADDR[3]", signal)))
