"""Keep the hold experiment's complete costs paired with its own first route."""
import json
from pathlib import Path
import unittest

import corners
from reserve import stage

HERE = Path(__file__).resolve().parent
FOLDER = HERE / "reserve/results"
PAGE = HERE.parents[1] / "docs/codex-experiment-2.md"
COSTS = ("cells", "area_um2", "wire_um", "setup_ns", "hold_ns")
REQUIRED = (40, 47, 48)


def read(path):
    return json.loads(path.read_text())


class HoldResults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.builds = {file.name: read(file) for file in FOLDER.glob("*.json")}

    def test_same_design_and_placement(self):
        for name, row in self.builds.items():
            with self.subTest(name=name):
                request = row["request"]
                first = read(HERE / f"results/base-{request}.json")
                selection = row["selection"]
                self.assertEqual(selection["base"], stage.MAIN)
                self.assertEqual(selection["src"], stage.SRC)
                self.assertEqual(selection["request"], request)
                hashes = selection["inputs_sha256"]
                self.assertEqual(set(hashes), set(stage.INPUTS))
                self.assertEqual(hashes["def"], first["def_sha256"])
                self.assertEqual(hashes["nl"], first["nl_sha256"])
                self.assertEqual(row["initial"], first["initial"])
                self.assertEqual(row["macro_um2"], first["macro_um2"])
                self.assertEqual(row["change"], {k: row[k] - first[k] for k in COSTS})
                compare = row["compare"]
                self.assertEqual(compare["positions_checked"], compare["original_cells_checked"])
                self.assertGreater(compare["positions_checked"], 40000)
                self.assertEqual(compare["pins_checked"], selection["selected"])
                self.assertEqual(selection["selected"], sum(selection["ports"].values()))
                self.assertEqual(selection["selected"], sum(selection["delay_types"].values()))
                branches = row["branches"]
                added = sum(compare["added"].values())
                self.assertEqual(added, sum(branches.values()) + branches.get("pair", 0))
                self.assertEqual(row["change"]["cells"], added + row["diodes_after"] - row["diodes_before"])

    def test_all_first_attempts_and_final_grids(self):
        for request, short, selected, adds, diodes in [
            (40, 52, 126, 95, 0), (47, 187, 246, 175, 0), (48, 524, 618, 306, 7)
        ]:
            with self.subTest(request=request):
                row = self.builds[f"guard330-{request}.json"]
                self.assertEqual(row["selection"]["guard_ns"], 0.330)
                self.assertEqual(row["selection"]["below_target"], short)
                self.assertEqual(row["selection"]["selected"], selected)
                self.assertEqual(sum(row["compare"]["added"].values()), adds)
                self.assertEqual(row["diodes_after"] - row["diodes_before"], diodes)
                self.assertEqual(row["remaining_below_target"], 2 if request == 48 else 0)
                self.assertEqual(row["remaining_already_delayed"], 0)
                self.assertEqual(row["fanout"], int(request == 48))
                self.assertEqual(corners.verified(row), request != 48)
                for name in corners.CORNERS:
                    self.assertEqual(row["corners"][name]["fanout"], row["fanout"])
                self.assertEqual(row["worst_hold"]["pin"], "RESET_B" if request == 48 else "D")
                self.assertEqual(row["hold_ns"] >= 0.300, request != 48)
        for row in self.builds.values():
            self.assertTrue(row["VPWR_connected"] and row["VGND_connected"])
            self.assertEqual(row["checks"]["supply_stripes"], 22)
            self.assertEqual(row["librelane_status"], 0)
            self.assertEqual(row["disconnected"], 1)
            grid = row["grid_recheck"]
            self.assertEqual(grid["sdc_sha256"], row["selection"]["inputs_sha256"]["sdc"])
            self.assertNotEqual(grid["odb_sha256"], row["selection"]["inputs_sha256"]["odb"])
            for key in ("grid", "VPWR", "VGND"):
                self.assertEqual(grid[key], 0)
            for key in ("drc", "antenna", "antenna_pins", "open", "slew", "cap",
                        "setup_fail", "hold_fail", "grid"):
                self.assertEqual(row[key], 0, key)

    def test_notebook_numbers(self):
        page = PAGE.read_text().split("## More hold margin on the frozen chip\n")[1].split("\n## ")[0]
        for name, row in self.builds.items():
            with self.subTest(name=name):
                link = f'[{row["request"]}%](../experiments/design2/reserve/results/{name})'
                values = [link, f'{row["initial"]:g}%', *[f'{row[k]:,}' for k in COSTS[:3]],
                          *[f'{row[k]:+.6f}' for k in COSTS[3:]], str(row["grid"]),
                          f'{row["VPWR_mV"]:.3f}', f'{row["VGND_mV"]:.3f}']
                self.assertEqual(page.count("| " + " | ".join(values) + " |"), 1)
                diff = row["change"]
                changes = [f'{row["request"]}%', *[f'{diff[k]:+,}' for k in COSTS[:3]],
                           *[f'{diff[k]:+.6f}' for k in COSTS[3:]]]
                self.assertIn("| " + " | ".join(changes) + " |", page)


if __name__ == "__main__":
    unittest.main()
