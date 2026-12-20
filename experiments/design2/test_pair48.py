"""Keep the two-frame run tied to the actual driver, programs and netlists."""
import hashlib
import json
from pathlib import Path
import unittest

from prepare import REPO, git
from test_recent import read, tested_tree


P = Path(__file__).resolve().parent / "paired"


def record():
    return json.loads((P / "results.json").read_bytes())


class PairTests(unittest.TestCase):
    def test_two_full_frames(self):
        data = record()
        self.assertEqual(tested_tree(data["base"]), data["tree"])
        self.assertEqual(git(REPO, "rev-parse", data["tree"] + ":src"), data["source"])
        self.assertEqual(data["binary_sha256"],
                         read("concurrent")["trials"]["combined"]["binary_sha256"])
        expected = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in P.glob("*.py")}
        for rel in ("paced48/pace.pio", "paced48/paced.py", "paced48/send.py",
                    "ethernet48/line48.py"):
            p = P.parent / rel
            expected[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
        self.assertEqual(data["files"], expected)

    def test_gap_at_every_shared_address(self):
        data = record()
        for mode, count, devices in (("measured", 10, 9), ("phases", 2, 25)):
            self.assertEqual(data[mode]["cases"], count)
            self.assertEqual(data[mode]["chips"], devices)
        self.assertGreater(data["measured"]["clocks"], 1_000_000)
        self.assertGreater(data["phases"]["clocks"], 25 * 60_000)
        schedule = json.loads((P.parent / "schedule/results.json").read_bytes())
        limit = schedule["bound"]["lead"]
        for gap, addr in data["measured"]["gaps"].values():
            self.assertGreaterEqual(gap, limit)
            self.assertTrue(261 <= addr <= 760)
        self.assertGreaterEqual(data["phases"]["gaps"]["all_24"], limit)

    def test_match_the_three_routed_layouts(self):
        data = record()
        rows = data["pins"]
        self.assertEqual([r.get("request") for r in rows], [None, 40, 47, 48])
        self.assertEqual(len({r["end_ps"] for r in rows}), 1)
        self.assertEqual(len({r["overlap_ps"] for r in rows}), 1)
        self.assertGreaterEqual(rows[0]["overlap_ps"], 1_220_000_000)
        self.assertEqual(data["period_ps"], 20834)
        expected = (1514 + 8 + 4) * 8 * 4.8
        for row in rows:
            self.assertLess(abs(row["output_clocks"] - expected), 32)
        for row in rows[1:]:
            name = f"routed-{row['request']}.json"
            layout = json.loads((P.parent / "results" / name).read_bytes())
            self.assertEqual(layout["src"], data["source"])
            self.assertEqual(layout["nl_sha256"], row["nl_sha256"])


if __name__ == "__main__":
    unittest.main()
