# SPDX-License-Identifier: Apache-2.0
"""The historical check-only view and mixed tool versions must fail closed."""
import json
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]/"design2"))
from verify import BASE, HOLD, MACRO, PDK, ROUTE, VERSION, completed, configuration
from measure import ir_step


class Flow(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.run = Path(self.temp.name)
        self.lef = f"/kit/{PDK}/libs.ref/sg13cmos5l_sram/lef/{MACRO}.lef"
        self.cfg = dict(PDK=PDK, PDK_ROOT="/kit", MACROS={MACRO: {"lef": [self.lef]}},
                        meta=dict(librelane_version=VERSION, substituting_steps=BASE | ROUTE),
                        RUN_IRDROP_REPORT=True, RUN_LVS=True, ERROR_ON_PDN_VIOLATIONS=True,
                        ERROR_ON_ILLEGAL_OVERLAPS=True, ERROR_ON_LVS_ERROR=True, ERROR_ON_TR_DRC=True,
                        MAGIC_EXT_USE_GDS=False, DRT_OPT_ITERS=60, OPENROAD_THREADS=5, CLOCK_PERIOD=20.833333)

    def test_substitution(self):
        for held, steps in ((True, HOLD), (False, ROUTE)):
            cfg = self.cfg
            cfg["meta"]["substituting_steps"] = BASE | steps
            self.assertEqual(configuration(cfg, held), self.lef)
            for key in ("RUN_IRDROP_REPORT", "ERROR_ON_ILLEGAL_OVERLAPS", "RUN_LVS"):
                with self.assertRaises(ValueError):
                    configuration(dict(cfg, **{key: False}), held)
            cfg["meta"]["substituting_steps"]["Magic.SpiceExtraction"] = "Mimic.Magic.SpiceExtraction"
            with self.assertRaises(ValueError):
                configuration(cfg, held)

    def test_substituted_lef(self):
        step = self.run/"01-magic-spiceextraction"
        step.mkdir()
        name = "Magic.SpiceExtraction"
        (step/"config.json").write_text(json.dumps(dict(meta=dict(step=name, librelane_version=VERSION))))
        (step/"state_out.json").write_text("{}")
        env = step/"_env.tcl"
        env.write_text("set ::env(MACRO_LEFS) " + self.lef)
        completed(self.run, name, self.lef)
        env.write_text("set ::env(MACRO_LEFS) /tmp/mimic_check.lef")
        with self.assertRaises(ValueError):
            completed(self.run, name, self.lef)

    def test_mixed_ir(self):
        (self.run/"resolved.json").write_text(json.dumps(self.cfg))
        old = self.run/"64-mimic-openroad-irdropreport"
        new = self.run/"64-openroad-irdropreport"
        new.mkdir()
        self.assertEqual(ir_step(self.run), new)
        old.mkdir()
        with self.assertRaises(ValueError):
            ir_step(self.run)
        new.rmdir()
        with self.assertRaises(ValueError):
            ir_step(self.run)


if __name__ == "__main__":
    unittest.main()
