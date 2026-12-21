"""Check the census independently of the list of recorded outcomes."""
from collections import Counter
import hashlib
import re
import unittest

import inventory as faults


class Census(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = faults.candidate()
        cls.root, cls.mutate = cls.work.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.work.__exit__(None, None, None)

    def test_diff(self):
        # Read every plus line from an ordinary patch with context. The
        # campaign uses zero-context hunk headers and line ranges instead.
        for name in faults.files():
            patch = faults.diff(name, 3).splitlines()
            fresh = set()
            at = None
            for line in patch:
                if line.startswith("@@"):
                    at = int(re.search(r"\+(\d+)", line)[1])
                elif at and line.startswith(("+", " ")):
                    if line.startswith("+"):
                        fresh.add(at)
                    at += 1
            self.assertEqual(faults.new_lines(name), fresh, name)

    def test_edits(self):
        seen = set()
        for fault in faults.changed(self.mutate):
            name, start, length, replacement, label = fault
            text = (self.mutate.SRC / name).read_text()
            self.assertNotEqual(text[start:start+length], replacement)
            mutant = text[:start] + replacement + text[start+length:]
            self.assertEqual(faults.digest(self.mutate, fault),
                             hashlib.sha256(mutant.encode()).hexdigest())
            self.assertNotIn(label, seen)
            seen.add(label)
        expected = {m[4] for m in self.mutate.all_candidates(faults.files())
                    if int(m[4].split(":")[1]) in faults.new_lines(m[0])}
        self.assertTrue(expected <= seen)
        self.assertEqual(faults.files(), ["mimic_core.v", "mimic_mrx.v", "mimic_regs.vh"])
        self.assertEqual(sum(s.startswith("mimic_regs.vh:") for s in seen), 2)

    def test_old_sites(self):
        cases = faults.old(self.root, self.mutate)
        self.assertEqual(len(cases), 72)
        self.assertEqual(Counter(tag for _, tag in cases),
                         Counter({"E": 29, "W": 1, "C": 8, "C/P/T": 1, "P": 12,
                                  "P/T": 2, "S": 6, "T": 3, "L": 2, "L/T": 1, "B": 7}))


if __name__ == "__main__":
    unittest.main()
