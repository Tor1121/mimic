# SPDX-License-Identifier: Apache-2.0
"""Exercise the real CLI with one stripe and the first dev4 feedback box."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from overlaps import FIELD, inspect

DEF = """UNITS DISTANCE MICRONS 1000 ;
COMPONENTS 1 ;
- u_core.u_store.u_sram RM_IHPSG13_1P_1024x16_c2_bm_bist + FIXED ( 3360 3780 ) FS ;
END COMPONENTS
SPECIALNETS 1 ;
- VPWR + ROUTED Metal4 2810 + SHAPE STRIPE ( 9025 3780 ) ( 9025 706860 ) ;
END SPECIALNETS
"""


class Feedback(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run = Path(tmp.name)
        self.chip = HERE.parents[2]
        self.step = self.run/"70-magic-spiceextraction"
        sta = self.run/"57-openroad-stapostpnr"
        self.layout = self.run/"final/def/chip.def"
        for p in (sta, self.step, self.layout.parent):
            p.mkdir(parents=True)
        self.layout.write_text(DEF)
        state = {"def": str(self.layout)}
        (sta/"state_out.json").write_text(json.dumps(state))
        (self.step/"state_in.json").write_text(json.dumps(state))
        state["metrics"] = {FIELD: 1}
        (self.step/"state_out.json").write_text(json.dumps(state))
        (self.run/"final/metrics.json").write_text(json.dumps(state["metrics"]))
        self.feedback = self.step/"feedback.txt"
        self.good = "".join((HERE.parent/"evidence/dev4/reference-feedback.txt").read_text().splitlines(True)[:2])
        self.feedback.write_text(self.good)

    def test_original_gap(self):
        audit = inspect(self.chip, self.run)
        self.assertEqual((audit["entries"], audit["stretches"]), (1, 1))

    def test_corrupt_boxes(self):
        for feedback, reason in (
            (self.good.replace("obsm4", "obsm3"), "another kind"),
            (self.good.replace("59007 1756 60231", "69000 1756 69010"), "outside every macro"),
            (self.good.replace("1524 59007 1756", "2200 59007 2300"), "not inside one supply stripe"),
            (self.good.replace("59007 1756 60231", "58000 1756 58500"), "on a real shape"),
            ("", "every extraction entry"), (self.good*2, "every extraction entry"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.feedback.write_text(feedback)
                inspect(self.chip, self.run)

    def test_different_def(self):
        (self.step/"state_in.json").write_text('{"def":"another.def"}')
        with self.assertRaisesRegex(ValueError, "timed DEF"):
            inspect(self.chip, self.run)


if __name__ == "__main__":
    unittest.main()
