# SPDX-License-Identifier: Apache-2.0
"""Synthetic inventory with an explicit sink list and a 16-output SRAM."""
from copy import deepcopy
from io import BytesIO
import unittest

from inventory import RAM, compare, predict, raw_sdf, vpi


LIB = '''  cell (sg13cmos5l_mock) {
    pin (A) {
      direction : "input";
      timing () {
        related_pin : "A";
        timing_type : min_pulse_width;
      }
    }
    pin (X) {
      direction : "output";
      timing () {
        related_pin : "A";
      }
      timing () {
        related_pin : "A";
        sdf_cond : "A";
      }
    }
  }
'''


def fixture():
    net = ["module fixture (clk, ena, rst_n, ui_in, uio_in, uo_out, uio_out, uio_oe);",
           " input clk;", " input ena;", " input rst_n;", " input [7:0] ui_in;", " input [7:0] uio_in;"]
    net.extend(f" output [7:0] {p};" for p in ("uo_out", "uio_out", "uio_oe"))
    wires, paths, cells = [], [], []
    for i in range(8):
        src = "clk" if i == 0 else "ena"
        name = f"g[{i}]"
        net.append(f" sg13cmos5l_mock \\{name}  (.A({src}), .X(uio_oe[{i}]));")
        wires.extend([(src, name + ".A"), (name + ".X", f"uio_oe[{i}]")])
        paths.append(f"sdfinst{i} A X 10 20")
        cells.extend([' (CELL', '  (CELLTYPE "sg13cmos5l_mock")', f"  (INSTANCE {name})", "  (DELAY",
                      "   (ABSOLUTE", "    (IOPATH A X (1) (2))", "    (COND A",
                      "     (IOPATH A X (2) (3)))", "   )", "  )", "  (TIMINGCHECK", "  )", " )"])
    ports = []
    for port in ("CLK REN WEN MEN DLY BIST_EN BIST_CLK BIST_REN BIST_WEN BIST_MEN "
                 "ADDR BIST_ADDR BIST_BM BIST_DIN BM DIN").split():
        width = 10 if port.endswith("ADDR") else 16 if port.endswith(("BM", "DIN")) else 1
        payload = "clk" if width == 1 else "{" + ", ".join(["clk"] * width) + "}"
        ports.append(f".A_{port}({payload})")
        for n in range(width):
            suffix = "" if width == 1 else f"[{n}]"
            wires.append(("clk", f"mem.A_{port}{suffix}"))
    outputs = [f"{p}[{i}]" for p in ("uo_out", "uio_out") for i in range(8)]
    ports.append(".A_DOUT({" + ",".join(reversed(outputs)) + "})")
    net.extend([f" {RAM} mem (" + ", ".join(ports) + ");", "endmodule"])
    cells.extend([" (CELL", f'  (CELLTYPE "{RAM}")', "  (INSTANCE mem)", "  (DELAY", "   (ABSOLUTE"])
    for n, dst in enumerate(outputs):
        wires.append((f"mem.A_DOUT[{n}]", dst))
        cells.append(f"    (IOPATH A_CLK A_DOUT[{n}] (3) (4))")
    cells.extend(["   )", "  )", "  (TIMINGCHECK", "  )", " )"])
    paths.extend(["mem A_CLK A_DOUT 3000 4000", "mem A_BIST_CLK A_DOUT 1000 1000"])
    sdf = ["(DELAYFILE", ' (DESIGN "fixture")', " (DIVIDER .)", " (VOLTAGE 1.320::1.320)",
           " (TEMPERATURE -40.000::-40.000)", " (TIMESCALE 1ns)", " (CELL",
           '  (CELLTYPE "fixture")', "  (INSTANCE)", "  (DELAY", "   (ABSOLUTE"]
    sdf += [f"    (INTERCONNECT {a} {b} (1) (2))" for a, b in wires]
    sdf += ["   )", "  )", " )", *cells, ")"]
    return "\n".join(net), "\n".join(sdf), "\n".join(paths)


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.net, cls.sdf, cls.paths = fixture()
        cls.inv = predict(cls.net, LIB)

    def test_known_totals(self):
        self.assertEqual(self.inv.totals(), dict(wire_delays=126, paths_checked=9,
                                               ignored_conditions=8, ignored_check_blocks=8, extra_paths=1))
        raw_sdf(BytesIO(self.sdf.encode()), self.inv, "fast")
        vpi(BytesIO(self.paths.encode()), self.inv)

    def test_damage(self):
        for bad, replace in [
            ("(VOLTAGE 1.320::1.320)", ""),
            ("-40.000::-40.000", "125.000::125.000"),
            ("(TIMESCALE 1ns)", "(TIMESCALE 1ps)"),
            ("    (INTERCONNECT clk g[0].A (1) (2))", ""),
            ("clk g[0].A", "ena g[0].A"),
            ("ena g[1].A", "clk g[0].A"),
            ("g[0].X uio_oe[0]", "g[0].X uio_oe[3]"),
            ("mem.A_DOUT[3]", "mem.A_DOUT[5]"),
            ("    (IOPATH A X (1) (2))", ""),
            ("    (IOPATH A X (1) (2))", "    (IOPATH A X (1) (2))\n    (IOPATH A X (1) (2))"),
            ("    (COND A\n     (IOPATH A X (2) (3)))", ""),
            ("     (IOPATH A X (2)", "     (IOPATH B X (2)"),
            ("  (TIMINGCHECK\n  )", ""),
            ("    (IOPATH A_CLK A_DOUT[3] (3) (4))", ""),
            ("IOPATH A_CLK A_DOUT[3]", "IOPATH A_CLK A_DOUT[2]"),
        ]:
            with self.subTest(bad=bad, replace=replace):
                changed = self.sdf.replace(bad, replace, 1)
                self.assertNotEqual(changed, self.sdf)
                with self.assertRaises(ValueError):
                    raw_sdf(BytesIO(changed.encode()), self.inv, "fast")

    def test_readback(self):
        for old, new in (("sdfinst1", "sdfinst2"), ("A_BIST_CLK", "A_CLK"), ("sdfinst1 A X 10 20\n", "")):
            with self.subTest(old=old), self.assertRaises(ValueError):
                vpi(BytesIO(self.paths.replace(old, new).encode()), self.inv)

    def test_receipt(self):
        expected = dict(nl_sha256="abc", corner="fast", timing=self.inv.totals(), warnings=16)
        record = dict(nl_sha256="abc", timing=dict(self.inv.totals(), corner="fast"), macro={"warnings": 16})
        compare([record], expected)
        for key in expected["timing"]:
            changed = deepcopy(record)
            changed["timing"][key] -= 1
            with self.subTest(key=key), self.assertRaises(ValueError):
                compare(changed, expected)
        with self.assertRaises(ValueError):
            compare([record, record], expected)
        with self.assertRaises(ValueError):
            compare(dict(record, corner="slow"), expected)
        for key in ("sdf_sha256", "paths_sha256"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                compare(dict(record, **{key: "a"}), dict(expected, **{key: "b"}))


if __name__ == "__main__":
    unittest.main()
