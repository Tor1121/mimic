"""Check the common gate transcript and its notebook rows against the routes."""
import hashlib
import json
from pathlib import Path
import unittest

from startup import observe

ROOT = Path(__file__).resolve().parent
HERE = ROOT / "startup"


class Startup(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((HERE / "receipts.json").read_bytes())
        self.notebook = (ROOT.parents[1] / "docs/codex-experiment-2.md").read_text().splitlines()
        self.body = (HERE / "startup.txt").read_text()

    def test_exact_transcript_and_notebook(self):
        self.assertEqual([r['request'] for r in self.rows[:3]], [40, 47, 48])
        self.assertEqual(len(self.rows), len({r['nl_sha256'] for r in self.rows}))
        for row in self.rows:
            layout = json.loads((ROOT / row["layout"]).read_bytes())
            net = row["nl_sha256"]
            log = "Netlist " + net + "\n" + self.body
            self.assertEqual(hashlib.sha256(log.encode()).hexdigest(), row["transcript_sha256"])
            self.assertEqual(dict(observe.audit(log, layout), layout=row["layout"],
                                  transcript_sha256=row["transcript_sha256"]), row)
            link = f"[`{net[:12]}`](../experiments/design2/{row['layout']})"
            n, m = row["rises"]
            expected = (f"| {row['request']}% | {link} | {n:,} | {m:,} | Fall after 98 | "
                        f"Rise {row['forced_unknown_at']} |")
            self.assertEqual(self.notebook.count(expected), 1, expected)

    def test_bad_transcripts(self):
        for row in self.rows:
            log = "Netlist " + row["nl_sha256"] + "\n" + self.body
            for bad in (log.replace(row["nl_sha256"], "another route"),
                        log.replace("pad0=1, 56422", "pad0=0, 56422"),
                        log.replace("state at rise 150", "state at rise 151"),
                        log.replace("edge 98 0 2041732", "edge 97 0 2041732"),
                        log.replace("frame=0", "frame=x"), log + "FATAL: extra\n"):
                with self.assertRaises(ValueError):
                    observe.audit(bad, row)


if __name__ == "__main__":
    unittest.main()
