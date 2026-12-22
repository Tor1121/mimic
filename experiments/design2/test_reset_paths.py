"""Measure the falling assertion of reset, including the actual wire to each cell."""
import unittest

from startup import reset_paths

NET = r"""
 sg13cmos5l_dfrbpq_1 first (.RESET_B(rst_n), .Q(internal));
 sg13cmos5l_buf_1 route (.A(internal), .X(local));
 sg13cmos5l_dlhrq_1 \sm[1].word (.RESET_B(local), .Q(bit0));
"""
DELAYS = r"""
 (TIMESCALE 1ns)
    (INTERCONNECT rst_n first.RESET_B (0.003:0.004:0.005) (0.007:0.008:0.009))
    (INTERCONNECT first.Q route.A (0.003:0.004:0.005) (0.008:0.009:0.011))
    (INTERCONNECT route.X sm\[1\]\.word.RESET_B (0.001:0.001:0.001) (0.012:0.013:0.014))
  (INSTANCE first)
    (IOPATH RESET_B Q () (0.000:0.000:0.000))
  (INSTANCE route)
    (IOPATH A X (0.201:0.205:0.210) (0.127:0.218:0.323))
  (INSTANCE sm\[1\]\.word)
    (IOPATH RESET_B Q () (0.000:0.000:0.000))
"""


class ResetPaths(unittest.TestCase):
    def test_gate_rounding_leaves_each_wire_alone(self):
        slow = reset_paths.arrivals(NET, DELAYS, "slow")
        self.assertEqual(slow, [("internal", 9, 9, 0), ("bit0", 357, 354, 2)])
        fast = reset_paths.arrivals(NET, DELAYS, "fast")
        self.assertEqual(fast, [("internal", 7, 7, 0), ("bit0", 154, 157, 2)])

    def test_no_guess_at_a_missing_arc(self):
        for old, new in [
                ("TIMESCALE 1ns", "TIMESCALE 1ps"), ("INTERCONNECT rst_n", "INTERCONNECT idle"),
                ("INTERCONNECT first.Q", "INTERCONNECT route.X"), ("IOPATH A X", "IOPATH B X"),
                ("0.127:0.218:0.323", "0.127:0.218:"), ("route.X", "unknown.X"),
                ("sm\\[1\\]\\.word.RESET_B", "sm\\[2\\]\\.word.RESET_B")]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                reset_paths.arrivals(NET, DELAYS.replace(old, new), "slow")
        for change in [NET.replace(".RESET_B(local)", ".RESET_B(internal)"),
                       NET.replace("buf_1", "inv_1"), NET + NET]:
            with self.assertRaises(ValueError):
                reset_paths.arrivals(change, DELAYS, "fast")


class PublishedPaths(unittest.TestCase):
    def test_each_edge_budget_matches_its_netlist(self):
        import json
        from pathlib import Path

        lab = Path(__file__).resolve().parent
        page = (lab.parents[1] / "docs/codex-experiment-2.md").read_text().splitlines()
        receipts = json.loads((lab / "startup/receipts.json").read_bytes())
        rows = json.loads((lab / "startup/reset-arrivals.json").read_bytes())
        annotated = json.loads((lab / "delays/results.json").read_bytes())["exchange"]
        delays = {(r["nl_sha256"], r["corner"]): r["sdf_sha256"] for r in annotated}
        self.assertEqual([r["layout"] for r in rows], [r["layout"] for r in receipts])
        for row, receipt in zip(rows, receipts):
            layout = json.loads((lab / row["layout"]).read_bytes())
            prefix = "Original" if row["layout"].startswith("results/") else "Extra hold"
            slow, fast = row["slow"], row["fast"]
            for name, entry in (("slow", slow), ("fast", fast)):
                self.assertEqual(entry["nl_sha256"], layout["nl_sha256"])
                self.assertEqual(entry["corner"], name)
                self.assertEqual(entry["registers"], receipt["stored_bits"])
                if prefix == "Original":
                    self.assertEqual(entry["sdf_sha256"], delays[entry["nl_sha256"], name])
                self.assertLess(entry["last_ps"], 20834)
                self.assertLess(entry["mrx_ps"], 10416)
                late = entry["late_rounded"]
                self.assertEqual(sorted(set(late)), late)
                self.assertTrue(all(0 <= bit < entry["registers"] for bit in late))
                self.assertEqual(len(late), sum(entry["late_locations"].values()))
                self.assertEqual(entry["last_rounded_ps"] > 10416, bool(late))
                self.assertEqual(entry["last_ps"] > 10416, entry["late_raw"] > 0)
            self.assertEqual(fast["max_cells"], slow["max_cells"])
            self.assertEqual((fast["late_raw"], fast["late_rounded"]), (0, []))
            line = (f"| {prefix} | {layout['request']}% | {slow['max_cells']} | {slow['last_ps']:,} "
                    f"| {fast['last_ps']:,} | {slow['mrx_ps']:,} | {slow['late_raw']} "
                    f"| {len(slow['late_rounded'])} |")
            self.assertEqual(page.count(line), 1, line)
