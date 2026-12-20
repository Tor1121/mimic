"""The quick guide names real registers and points to tested examples."""
import re
import unittest

from prepare import HERE, REPO


class FeatureMap(unittest.TestCase):
    def test_program_links_and_registers(self):
        page = (REPO / "docs/codex-experiment-2.md").read_text()
        section = page.split("### Which change helps my program?\n")[1].split("\n## ")[0]
        anchors = [re.sub(r"[^a-z0-9 -]", "", title.lower()).replace(" ", "-")
                   for title in re.findall(r"^#{2,3} (.+)$", page, re.M)]
        lines = [s for s in section.splitlines() if s.startswith("| [")]
        trials = ["match", "extension/rxfast", "crc", "fifth", "store", "queue"]
        for line, trial in zip(lines, trials, strict=True):
            with self.subTest(trial=trial):
                links = re.findall(r"\]\(#([^)]+)\)", line)
                self.assertGreaterEqual(len(links), 1)
                for link in links:
                    self.assertEqual(anchors.count(link), 1)
                column = line.split("|")[2]
                patch = (HERE / (trial + ".patch")).read_text()
                regs = re.findall(r"^\+localparam \[6:0\]\s+A_(\w+) = 7'h([0-9a-fA-F]+);", patch, re.M)
                self.assertTrue(regs)
                names = [name for name, _ in regs if not name.endswith("_BASE")]
                self.assertEqual(re.findall(r"`([A-Z_]+)`", column), names)
                numbers = [int(k, 16) for k in re.findall("0x([0-9A-F]+)", column)]
                expected = [int(k, 16) for _, k in regs]
                if trial == "fifth":
                    expected.append(expected[-1] + 15)
                self.assertEqual(numbers, expected)


if __name__ == "__main__":
    unittest.main()
