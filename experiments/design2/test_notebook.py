"""Every published measurement must match the underlying final-route row."""
import json
from pathlib import Path
import re
import unittest

HERE = Path(__file__).resolve().parent
NOTEBOOK = HERE.parents[1] / "docs" / "codex-experiment-2.md"


class Notebook(unittest.TestCase):
    def test_all_route_rows(self):
        page = NOTEBOOK.read_text().splitlines()
        files = sorted((HERE / "results").glob("*.json"))
        self.assertGreaterEqual(len(files), 3)
        for file in files:
            with self.subTest(file=file.name):
                record = json.loads(file.read_text())
                if "setup_ns" not in record:
                    # A failed route must explain exactly where the flow stopped.
                    self.assertTrue(record["stopped_at"])
                    self.assertTrue(any(f"results/{file.name})" in row for row in page))
                    continue
                request = record["request"]
                url = f"../experiments/design2/results/{file.name}"
                link = f"[{request}%]({url})"
                matches = [line for line in page if line.startswith(f"| {link} |")]
                self.assertEqual(len(matches), 1)
                cells = [col.strip() for col in matches[0].strip("|").split("|")]
                self.assertEqual(cells, [link, f'{record["initial"]:g}%',
                                         f'{record["cells"]:,}', f'{record["area_um2"]:,}',
                                         f'{record["wire_um"]:,}', f'{record["setup_ns"]:+.4f}',
                                         f'{record["hold_ns"]:+.4f}', str(record["grid"]),
                                         f'{record["VPWR_mV"]:.3f}', f'{record["VGND_mV"]:.3f}'])
                self.assertEqual(request, int(re.search(r"-(\d+)\.json$", file.name)[1]))


if __name__ == "__main__":
    unittest.main()
