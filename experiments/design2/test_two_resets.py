"""The same edge must count once, even if several taps change together."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from startup import predict_reset, reset_edge, reset_paths, two_resets

HERE = Path(__file__).resolve().parent / "startup"


class Probe(unittest.TestCase):
    def test_half_tick_conversion(self):
        differences = [i for i in range(1000) if reset_paths.decimal_ps(i) != two_resets.cell_ps(i)]
        self.assertEqual(differences, [145, 285, 565, 575])
        self.assertEqual(two_resets.cell_ps(285), 280)
        self.assertEqual(two_resets.cell_ps(286), 290)

    def test_annotated_buffer_for_each_decimal_below_a_nanosecond(self):
        # Reproduce the cell and bench timescales in the real simulation.
        header = """`timescale 1ns/10ps
module cell1(input A, output X);
    buf(X, A);
    specify
        (A => X) = (1, 1);
    endspecify
endmodule
`timescale 1ns/1ps
module setup;
    initial $sdf_annotate("step.sdf", tb);
endmodule
`timescale 1ps/1ps
module tb;
    reg pin = 1;
    initial begin #5000 pin = 0; #2000 $finish; end
"""
        source = [header]
        sdf = ['(DELAYFILE (SDFVERSION "3.0") (TIMESCALE 1ns)']
        for i in range(1000):
            source.append(f"wire y{i}; cell1 a{i}(pin, y{i});")
            source.append(f'always @(negedge y{i}) $display("STEP {i} %0d", $time-5000);')
            value = f"0.{i:03}"
            sdf.append(f'(CELL (CELLTYPE "cell1") (INSTANCE a{i}) '
                       f'(DELAY (ABSOLUTE (IOPATH A X ({value}) ({value})))))')
        with TemporaryDirectory() as d:
            work = Path(d)
            (work / "step.v").write_text("\n".join(source + ["endmodule", ""]))
            (work / "step.sdf").write_text("\n".join(sdf + [")", ""]))
            subprocess.run(["iverilog", "-g2012", "-gspecify", "-ginterconnect", "-Tmax",
                            "-o", "step", "step.v"], cwd=d, check=True)
            data = subprocess.check_output(["vvp", "step"], cwd=d, text=True, stderr=subprocess.STDOUT)
        self.assertNotRegex(data, "WARNING|ERROR|FATAL")
        observed = sorted(line for line in data.splitlines() if line.startswith("STEP "))
        expected = sorted(f"STEP {i} {two_resets.cell_ps(i)}" for i in range(1000))
        self.assertEqual(observed, expected)

    def test_scalar_taps_and_a_real_glitch(self):
        with TemporaryDirectory() as d:
            work = Path(d)
            (work / "first.vh").write_text("wire incoming = rst_n;\n")
            (work / "timed.vh").write_text("""
wire [3:0] resets;
wire saved = 0;
assign outputs = 0;
assign enable = 0;
assign drive = 0;
reg glitch = 0;
reg sync, released;
always @(posedge clk or negedge rst_n)
    if (!rst_n) {released, sync} <= 0;
    else {released, sync} <= {sync, 1'b1};
initial if ($test$plusargs("fault")) begin #100 glitch=1; #10 glitch=0; end
assign #5 resets[0] = rst_n;
assign #5 resets[1] = rst_n;
assign #8 resets[2] = rst_n | glitch;
assign #9 resets[3] = released;
""")
            subprocess.run(["iverilog", "-g2012", "-gspecify", "-ginterconnect", "-s", "tb",
                            "-o", "image", HERE / "two_resets.sv"], cwd=d, check=True)
            data = subprocess.check_output(["vvp", "image"], cwd=d, text=True)
            self.assertEqual(data.count("ALL 4"), 2)
            for start, part in zip((0, 200000), data.split("ALL 4")[:2]):
                obs = reset_edge.compare(part.splitlines() + ["ALL 4"], [5, 5, 8, 9], 0, start)
                self.assertEqual(obs["sinks"], 4)
            bad = subprocess.run(["vvp", "image", "+fault"], cwd=d, text=True, capture_output=True)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("unexpected reset transition at tap 2", bad.stdout + bad.stderr)


class Receipts(unittest.TestCase):
    def setUp(self):
        self.measured = json.loads((HERE / "two-resets.json").read_bytes())
        self.seen = json.loads((HERE / "timed-receipts.json").read_bytes())
        self.estimated = json.loads((HERE / "reset-arrivals.json").read_bytes())

    def test_both_corners_on_every_build(self):
        self.assertEqual(len(self.estimated), 6)
        self.assertCountEqual([(r["layout"], r["timing"]["corner"]) for r in self.seen],
                              [(r["layout"], c) for r in self.estimated for c in ("slow", "fast")])
        for r in self.seen:
            self.assertEqual(r["reset"]["state_ps"], r["reset"]["reset_ps"])
            self.assertEqual(r["state"], 5534)

    def test_observed_times_recreate_both_traces(self):
        title, *lines = (HERE / "reset-taps.tsv").read_text().splitlines()
        self.assertEqual(title, "index\tslow_ps\tfast_ps")
        rows = [tuple(map(int, line.split("\t"))) for line in lines]
        self.assertEqual([i for i, _, _ in rows], list(range(5534)))
        self.assertEqual(set(self.measured), {"slow", "fast"})
        page = (HERE.parents[2] / "docs/codex-experiment-2.md").read_text().splitlines()
        for column, corner in enumerate(("slow", "fast"), 1):
            result = self.measured[corner]
            layout = "results/routed-47.json"
            route, = [r[corner] for r in self.estimated if r["layout"] == layout]
            packet, = [r for r in self.seen if r["layout"] == layout and r["timing"]["corner"] == corner]
            flight = result["wire_ps"]
            self.assertEqual(flight, 4 if corner == "slow" else 2)
            cold = [row[column] for row in rows]
            warm = [t + flight for t in cold]
            self.assertEqual(max(warm), route["last_rounded_ps"])
            for group, start, first, data in [("initial", 0, 0, cold), ("later", 200000, flight, warm)]:
                trace = [f"INPUT {start} {first}"] + [f"SINK {i} {t}" for i, t in enumerate(data)] + ["ALL 5534"]
                self.assertEqual(reset_edge.compare(trace, warm, flight, start), result[group])
            late = [i for i, t in enumerate(cold) if t > 10416]
            self.assertTrue(set(late) <= set(route["late_rounded"]))
            checked = dict(result, first_late=late[:12])
            predict_reset.compare(checked, packet, result)
            for changed in (dict(checked, sdf_sha256=""), dict(checked, first_late=[-1]),
                            dict(checked, later=checked["initial"])):
                with self.assertRaises(ValueError):
                    predict_reset.compare(changed, packet, result)
            row = (f"| {corner} | {flight} | {result['rounded_differently']} | {len(late)} "
                   f"| {max(cold):,} | {max(warm):,} |")
            self.assertEqual(page.count(row), 1, row)


if __name__ == "__main__":
    unittest.main()
