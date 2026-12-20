"""The hold experiment can only delay selected inputs on the frozen chip."""
import json
import subprocess
import unittest

from reserve import choose, stage, verify


class Reserve(unittest.TestCase):
    def test_main_and_clock(self):
        tree = subprocess.check_output(
            ["git", "rev-parse", "HEAD:src"], cwd=stage.ROOT, text=True).strip()
        self.assertEqual(tree, stage.SRC)
        base = json.loads((stage.ROOT / "src/config.json").read_bytes())
        base["VERILOG_FILES"] = ["dir::driver.v"]
        base["FP_DEF_TEMPLATE"] = "dir::../tt/block.def"
        result = stage.overlay(base)
        changed = {k for k in base if base[k] != result[k]}
        self.assertEqual(changed, {"PDN_CFG", "FP_DEF_TEMPLATE", "VERILOG_FILES", "meta"})
        self.assertEqual(result["CLOCK_PERIOD"], 20.833333)
        self.assertEqual(result["VERILOG_FILES"], ["dir::src/driver.v"])
        self.assertEqual(result["meta"]["substituting_steps"]["+Project.RestoreObstructions"],
                         "Project.HoldReserve")
        self.assertEqual(base["meta"]["substituting_steps"]["-OpenROAD.DetailedRouting"],
                         "Project.RepairRouting")

    def test_selection(self):
        early = {f"r{i}/D": (v, choose.REGISTER)
                 for i, v in enumerate([.05, .14, .25, .29, .298, .33, .9])}
        late = {"r4/D": (.760, choose.REGISTER), "r3/D": (3, choose.REGISTER)}
        selected = choose.select(early, late, .33)
        self.assertEqual(list(selected.values()), ["pair", "long", "medium", "short", "small"])
        with self.assertRaisesRegex(ValueError, "Short and late"):
            choose.select(early, dict(late, **{"r1/D": (.51, choose.REGISTER)}), .33)
        with self.assertRaisesRegex(ValueError, "more hold paths"):
            choose.select({"r/D": (.2, choose.REGISTER)}, late, .33)
        with self.assertRaisesRegex(ValueError, "more setup paths"):
            choose.select(early, {}, .33)

    def test_reports_and_allowed_inputs(self):
        report = ("Startpoint: a\nEndpoint: b\n  0.3 ^ b/D (sg13cmos5l_dfrbpq_1)\n"
                  "    0.3 data arrival time\n  0.177135 slack (MET)\n")
        self.assertEqual(choose.times(report, .1771352)["b/D"], (.177135, choose.REGISTER))
        with self.assertRaisesRegex(ValueError, "disagree"):
            choose.times(report, .05)
        with self.assertRaisesRegex(ValueError, "Partial"):
            choose.times(report.split("slack")[0], .177135)
        self.assertTrue(choose.allowed("reg/RESET_B", choose.REGISTER))
        self.assertTrue(choose.allowed("row[3].g/GATE", choose.GATE))
        self.assertTrue(choose.allowed("ram/A_ADDR[9]", choose.RAM))
        self.assertTrue(choose.allowed("ram/A_DIN[15]", choose.RAM))
        for pin in ("A_ADDR[10]", "A_DIN[16]", "A_CLK", "A_BIST_EN", "VDD"):
            self.assertFalse(choose.allowed("ram/" + pin, choose.RAM))
        self.assertFalse(choose.allowed("reg/CLK", choose.REGISTER))

    def test_pin_groups(self):
        before = [("a", choose.REGISTER, {"D": "d"}),
                  ("b", choose.REGISTER, {"D": "d"}),
                  ("m", choose.RAM, {"A_ADDR": "{x, d}"})]
        after = [("a", choose.REGISTER, {"D": "p"}),
                 ("b", choose.REGISTER, {"D": "d"}),
                 ("m", choose.RAM, {"A_ADDR": "{x, p}"}),
                 ("h1", "sg13cmos5l_dlygate4sd3_1", {"A": "d", "X": "q"}),
                 ("h2", "sg13cmos5l_dlygate4sd2_1", {"A": "q", "X": "p"})]
        pins = {"a/D", "m/A_ADDR[0]"}
        self.assertEqual(verify.check_pins(before, after, pins)[0], 3)
        with self.assertRaisesRegex(ValueError, "selected pins"):
            verify.check_pins(before, after, {"a/D", "b/D"})
        wrong = after[:-1] + [("h2", "sg13cmos5l_buf_2", {"A": "x", "X": "p"})]
        with self.assertRaisesRegex(ValueError, "Wrong original net"):
            verify.check_pins(before, wrong, pins)
        loop = after[:-1] + [("h2", "sg13cmos5l_buf_2", {"A": "p", "X": "p"})]
        with self.assertRaisesRegex(ValueError, "Delay loop"):
            verify.check_pins(before, loop, pins)

    def test_placement(self):
        old = "COMPONENTS 1 ;\n - r cell + PLACED ( 11 22 ) N ;\nEND COMPONENTS"
        new = old.replace("COMPONENTS 1", "COMPONENTS 2").replace(
            "END COMPONENTS", " - b sg13cmos5l_buf_2 + PLACED ( 22 22 ) N ;\nEND COMPONENTS")
        self.assertEqual(verify.check_placement(old, new)[0], 1)
        with self.assertRaisesRegex(ValueError, "placement"):
            verify.check_placement(old, new.replace("11 22", "12 22"))
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            verify.check_placement(old, new.replace("sg13cmos5l_buf_2", "logic"))


if __name__ == "__main__":
    unittest.main()
