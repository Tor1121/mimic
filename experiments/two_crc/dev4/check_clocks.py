# SPDX-License-Identifier: Apache-2.0
"""Exercise the staged gate connectivity check and dev4 timing reader."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(sys.argv.pop(1)).resolve()))
from verif.layout.clock_gates import verify
from verif.layout.strength import choose


def chip(opens=()):
    lines = [f"sg13cmos5l_buf_8 b{i} (.A(clk), .X(clknet_leaf_{i}_clk));" for i in range(10)]
    for i in range(40):
        clk = "" if i in opens else f".CLK(clknet_leaf_{i//4}_clk), "
        lines.append(f"sg13cmos5l_lgcp_1 g{i} ({clk}.GATE(e{i}), .GCLK(q{i}));")
    return "\n".join(lines)


class Gates(unittest.TestCase):
    def test_repaired_and_unchanged(self):
        self.assertEqual(verify(chip([11]), chip()), ["g11"])
        self.assertEqual(verify(chip(), chip()), [])

    def test_only_the_lost_connection(self):
        for bad in (chip().replace("GATE(e0)", "GATE(e1)"),
                    chip().replace(".CLK(clknet_leaf_2_clk), .GATE(e11)", ".CLK(clknet_leaf_3_clk), .GATE(e11)"),
                    chip().replace("buf_8 b0", "buf_4 b0")):
            with self.assertRaises(ValueError):
                verify(chip([11]), bad)
        with self.assertRaises(ValueError):
            verify(chip([11, 12]), chip())

    def test_clock_source(self):
        for src in ("e5", "clknet_leaf_0_clk"):
            bad = chip().replace(".A(clk)", f".A({src})", 1)
            with self.assertRaises(ValueError):
                verify(bad, bad)


class Timing(unittest.TestCase):
    def test_inputs_and_reference(self):
        with TemporaryDirectory() as tmp:
            build = Path(tmp)
            run = build/"runs/wokwi"
            sta = run/"09-openroad-stapostpnr"
            corner = "nom_slow_1p08V_125C"
            slow = sta/corner
            slow.mkdir(parents=True)
            for name in ("nl/chip.nl.v", "spef/nom/chip.spef"):
                p = run/"final"/name
                p.parent.mkdir(parents=True)
                p.touch()
            (slow/"max.rpt").touch()
            (slow/"_env_thread.tcl").touch()
            pattern = "*_slow_1p08V_125C"
            cfg = dict(meta=dict(librelane_version="3.1.0.dev4"), FALLBACK_SDC="base.sdc",
                       CELL_LIBS={pattern: ["cell.lib"]}, PAD_LIBS={pattern: ["pad.lib"]},
                       MACROS={"memory": {"lib": {corner: ["memory.lib"]}}})
            (sta/"config.json").write_text(json.dumps(cfg))
            (sta/"state_out.json").write_text(json.dumps({"metrics": {"timing__setup__ws__corner:"+corner: .5}}))
            log = f"+ define_corners {corner}\n" + "".join(
                f"Reading cell library for the '{corner}' corner at '{lib}.lib'…\n"
                for lib in ("cell", "pad", "memory")) + "Reading design constraints file at 'base.sdc'…\n"
            (slow/"sta.log").write_text(log)
            result = SimpleNamespace(stdout="Reference 0.5\nEstimate 0.5\n", returncode=0)
            with patch("verif.layout.strength.subprocess.run", return_value=result) as sta_run:
                self.assertEqual(choose(build), {})
                commands = sta_run.call_args.kwargs["input"]
                self.assertEqual(commands.count(f"read_liberty -corner {corner} "), 3)
                self.assertIn("read_sdc {base.sdc}", commands)
                result.stdout = "Reference 0.49\nEstimate 0.49\n"
                with self.assertRaisesRegex(ValueError, "reference setup"):
                    choose(build)
                for term in ("memory.lib", "base.sdc", corner):
                    (slow/"sta.log").write_text(log.replace(term, "wrong"))
                    with self.assertRaisesRegex(ValueError, "dev4 slow corner"):
                        choose(build)
                self.assertEqual(sta_run.call_count, 2)


if __name__ == "__main__":
    unittest.main()
