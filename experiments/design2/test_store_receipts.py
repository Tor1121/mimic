"""Check the two complete SPI polls against their own routing records."""
import json
from pathlib import Path
import re
import unittest

HERE = Path(__file__).resolve().parent


def check_both(layout, text):
    # Ignore only the source location of $finish. Keep the simulated times.
    lines = [re.sub(r"^readback[.]sv:[0-9]+: ", "", line)
             for line in text.splitlines() if line]
    header = ["MHz 48", "Netlist " + layout["nl_sha256"]]
    if lines[:2] != header or lines[6:8] != header or len(lines) != 11:
        raise ValueError("need both runs on this netlist")
    if lines[2] != "CONTROL word=34 read=57359 state=57360 miso=57659 duration=5":
        raise ValueError("missing the unguarded interval")
    if lines[4] != "PASS poll rises=58323 transfers=156 writes=35 reads=36 bits=5534":
        raise ValueError("incomplete guard test")
    if (lines[8] != "INITIALIZED rises=9104 transfers=18 writes=1024 reads=1"
            or lines[9] != "PASS initialized rises=66668 transfers=172 writes=34 reads=36 bits=5534"):
        raise ValueError("incomplete cold start")
    finish = [re.fullmatch(r"\$finish called at ([0-9]+) \(1ps\)", lines[i]) for i in (3, 5, 10)]
    if not all(finish):
        raise ValueError("missing simulation time")
    old, guard, clear = [int(f[1]) for f in finish]
    # 100 ns per half SPI clock, 400 ns per transfer for select and gaps.
    short, full = (n * 200_000 + 400_000 for n in (24, 40))
    period = 20_834
    if guard - old != short + full or clear - old != 2 * short + 16 * full + 2048 * period:
        raise ValueError("SPI cost")
    if [(t + period // 2) // period for t in (old, guard, clear)] != [57670, 58323, 66668]:
        raise ValueError("rising edge count")


class Readback(unittest.TestCase):
    def test_transcripts(self):
        rows = json.loads((HERE / "startup/receipts.json").read_bytes())
        text = (HERE / "startup/readback.txt").read_text()
        notebook = (HERE.parents[1] / "docs/codex-experiment-2.md").read_text().splitlines()
        blocks = text.strip().split("### ")[1:]
        self.assertEqual([part.splitlines()[0] for part in blocks], [r["layout"] for r in rows])
        for row, part in zip(rows, blocks):
            layout = json.loads((HERE / row["layout"]).read_bytes())
            self.assertEqual(row["nl_sha256"], layout["nl_sha256"])
            body = part.split("\n", 1)[1]
            check_both(layout, body)
            kind = "Original" if row["layout"].startswith("results/") else "Extra hold"
            link = f"[`{row['nl_sha256'][:12]}`](../experiments/design2/{row['layout']})"
            line = f"| {kind} {layout['request']}%, {link} | 57,359 | 57,360 | 57,659 | 58,323 | 66,668 |"
            self.assertEqual(notebook.count(line), 1)
            other = next(r["nl_sha256"] for r in rows if r["nl_sha256"] != row["nl_sha256"])
            for word, error in [(row["nl_sha256"], other), ("duration=5", "duration=0"),
                                ("bits=5534", "bits=60"), ("writes=1024", "writes=1023"),
                                ("1388965450", "1388965449"), ("PASS poll", "FAIL poll")]:
                with self.subTest(layout=row["layout"], error=error), self.assertRaises(ValueError):
                    check_both(layout, body.replace(word, error, 1))


if __name__ == "__main__":
    unittest.main()
