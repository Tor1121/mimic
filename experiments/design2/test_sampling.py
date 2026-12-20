"""Do both clock edges still give the receiver time to read the same line?"""
import hashlib
import itertools
import json
from pathlib import Path
import tempfile
import unittest

from sampling.aperture import budget, threshold


LAB = Path(__file__).resolve().parent


def read(path):
    return json.loads((LAB / path).read_text())


class SampleLimits(unittest.TestCase):
    def test_clock_origin_and_path_sign(self):
        # A setup path with a 10 ns capture offset and 5 ns of slack
        # puts the last stable input change at 4 + 5 - 10 = -1 ns.
        # For hold the launch can be the rising edge after capture.
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for kind, start, slack, want in [("max", 0, 5, -1001), ("min", 20, 14, 1)]:
                stem = folder / f"6-fall-{kind}"
                check = "setup" if kind == "max" else "hold"
                text = (f"{start} {start}   clock clk (rise edge)\n"
                        f"4.0 {start + 4} ^ input external delay\n"
                        f"10.0 10.0   clock clk' (rise edge)\n"
                        "clock uncertainty\n"
                        f"library {check} time\n"
                        f"   {slack}   slack (MET)\n")
                meta = dict(type="check", path_type=kind, startpoint="uio_in[6]",
                            endpoint="ff/D", source_path=[dict(pin="ff/D")],
                            source_clock="clk", target_clock="clk", crpr=0,
                            source_clock_edge="rise", target_clock_edge="fall",
                            slack=slack * 1e-9)
                stem.with_suffix(".json").write_text(json.dumps(dict(checks=[meta])))
                stem.with_suffix(".txt").write_text(text)
                self.assertEqual(threshold(folder, 6, "fall", kind), ("ff/D", want))
                meta["target_clock_edge"] = "rise"
                stem.with_suffix(".json").write_text(json.dumps(dict(checks=[meta])))
                with self.assertRaisesRegex(ValueError, "edge"):
                    threshold(folder, 6, "fall", kind)

    def test_the_constant_part_is_just_an_unknown_phase(self):
        self.assertEqual(budget((500, 500), (500, 500)), 7270)
        self.assertEqual(budget((-150, 200), (300, 501)), 7270 - 326)
        self.assertEqual(budget((250, 600), (700, 901)), 7270 - 326)
        with self.assertRaisesRegex(ValueError, "Backwards"):
            budget((150, 100), (500, 600))

    def test_same_build_all_inputs_both_edges(self):
        data = read("sampling/results.json")
        for name, expected in data["scripts"].items():
            self.assertEqual(hashlib.sha256((LAB / "sampling" / name).read_bytes()).hexdigest(), expected)
        self.assertEqual(data["reference"], hashlib.sha256((LAB / "combined/edge_bounds.py").read_bytes()).hexdigest())
        results = data["rows"]
        corners = {k for k in read("results/routed-40.json")["corners"] if k.startswith("nom_")}
        self.assertEqual(len(corners), 3)
        self.assertCountEqual([(r["request"], r["corner"]) for r in results],
                              itertools.product((40, 47, 48), corners))
        self.assertEqual(len({r["report_sha256"] for r in results}), 9)
        for request in (40, 47, 48):
            selected = [row for row in results if row["request"] == request]
            layout = read(f"results/routed-{request}.json")
            self.assertEqual(data["source"], layout["src"])
            self.assertTrue(all(row["sha256"] == selected[0]["sha256"] for row in selected))
            self.assertEqual(selected[0]["sha256"]["nl"], layout["nl_sha256"])
            for row in selected:
                old = layout["corners"][row["corner"]]
                for field in ("setup_ns", "hold_ns"):
                    self.assertLess(abs(row[field] - old[field]), 0.001)
                self.assertEqual([r[0] for r in row["samples"]], list(range(16)))
                self.assertEqual(sum(row["states"].values()), 16)
                for pin, a, b, c, d, bound in row["samples"]:
                    self.assertEqual(bound, budget((a, b), (c, d)))
                    self.assertGreater(bound, 0)


class Page(unittest.TestCase):
    def test_timing_allowances_on_the_page(self):
        data = read("sampling/results.json")["rows"]
        page = (LAB.parents[1] / "docs/codex-experiment-2.md").read_text()
        part = page.split("### What happens to the Ethernet timing allowance after routing?")[1].split("\n### ")[0]
        for q in (40, 47, 48):
            group = [row for row in data if row["request"] == q]
            pin = {row["corner"].split("_")[1]: row["samples"][6][-1] for row in group}
            least = min(sample[-1] for row in group for sample in row["samples"])
            values = [pin["fast"], pin["typ"], pin["slow"], least]
            self.assertEqual(part.count(f"| {q}% | " + " | ".join(f"{n:,}" for n in values) + " |"), 1)
        self.assertIn(f"±{min(row['samples'][6][-1] for row in data) // 10 / 100:.2f} ns", part)


if __name__ == "__main__":
    unittest.main()
