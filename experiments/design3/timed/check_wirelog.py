# SPDX-License-Identifier: Apache-2.0
"""Controls for same-size damage to wire names, bit numbers, indices and assignments."""
from hashlib import sha256
from io import BytesIO
import unittest

from check_inventory import LIB, fixture
from inventory import compare, predict, raw_sdf
from wirelog import WireLog


LOG = """SDF INFO: Loading trial.sdf from timed_saved.sv:5
SDF INFO: trial.sdf:18: INTERCONNECT with port1 = clk index = 0, port2 = sdfinst0.A index = 0
SDF INFO: trial.sdf:18: Created a vpiInterModPath
SDF INFO: trial.sdf:18: Putting delay: 0.544000 for index 0
SDF INFO: trial.sdf:18: Putting delay: 0.505000 for index 1
SDF INFO: trial.sdf:19: INTERCONNECT with port1 = ui_in index = 7, port2 = sdfinst1.DIN index = 14
SDF INFO: trial.sdf:19: Substituting vpiPort with vpiPortBit for port1
SDF INFO: trial.sdf:19: Substituting vpiPort with vpiPortBit for port2
SDF INFO: trial.sdf:19: Created a vpiInterModPath
SDF INFO: trial.sdf:19: Putting delay: 0.004000 for index 0
SDF INFO: trial.sdf:20: INTERCONNECT with port1 = sdfinst1.Q index = 0, port2 = uio_oe index = 6
SDF INFO: trial.sdf:20: Created a vpiInterModPath
SDF INFO: trial.sdf:20: Putting delay: 0.003000 for index 0
SDF INFO: trial.sdf:20: Putting delay: 0.003000 for index 1
SDF WARNING: trial.sdf:42: COND not supported.
AUDIT_DONE
"""


def verify(text, corner="slow"):
    audit = WireLog(BytesIO(text.encode()), {"sdfinst0": "clk.tree", "sdfinst1": "mem[4]"}, corner)
    audit.wire(18, "clk", "clk.tree.A", ["(0.537:0.541:0.544)", "(0.499:0.502:0.505))"])
    audit.wire(19, "ui_in[7]", "mem[4].DIN[14]", ["(0.004:0.004:0.004))"])
    audit.wire(20, "mem[4].Q[0]", "uio_oe[6]", ["(0.003:0.003:0.003)", "(0.003:0.003:0.003))"])
    return audit.finish(), audit.wires, audit.assignments


class Ports(unittest.TestCase):
    def test_good(self):
        fast = LOG.replace("0.544", "0.537").replace("0.505", "0.499")
        for text, corner in ((LOG, "slow"), (fast, "fast")):
            self.assertEqual(verify(text, corner), (sha256(text.encode()).hexdigest(), 3, 5))
        with self.assertRaises(ValueError):
            verify(LOG, "fast")

    def test_faults(self):
        first = "SDF INFO: trial.sdf:18: Created a vpiInterModPath\n"
        for old, new in [("clk index", "ena index"), ("sdfinst0.A", "sdfinst1.A"),
                         ("ui_in index = 7", "ui_in index = 6"), ("index = 14", "index = 12"),
                         ("Q index = 0", "Q index = 1"), ("for index 1", "for index 0"),
                         ("0.544000", "0.543000"), ("18: INTERCONNECT", "19: INTERCONNECT"),
                         ("for port2", "for port1"), (first, ""), (first, first*2),
                         ("AUDIT_DONE", first), ("Putting delay:", "Put delay:"),
                         ("0.003000 for index 1", "0.003000 for index 0"),
                         ("uio_oe index = 6", "uo_out index = 6")]:
            changed = LOG.replace(old, new, 1)
            self.assertNotEqual(changed, LOG)
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                verify(changed)

    def test_integration(self):
        class Capture:
            def __init__(self):
                self.records = []

            def wire(self, *args):
                self.records.append(args)

        net, sdf, _ = fixture()
        inv, cap = predict(net, LIB), Capture()
        raw_sdf(BytesIO(sdf.encode()), inv, "fast", cap)
        self.assertEqual(len(cap.records), 126)
        self.assertEqual(cap.records[0], (12, "clk", "g[0].A", ["(1)", "(2))"]))
        expected = dict(nl_sha256="abc", corner="fast", timing=inv.totals(), warnings=16, log_sha256="a")
        receipt = dict(nl_sha256="abc", timing=dict(inv.totals(), corner="fast"), macro={"warnings": 16},
                       log_sha256="b")
        with self.assertRaisesRegex(ValueError, "log_sha256"):
            compare(receipt, expected)


if __name__ == "__main__":
    unittest.main()
