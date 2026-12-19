"""Check the extra main tests against the same eight Verilog executables."""
from collections import Counter
import json
import unittest

import combine
from compare_replay import summary
from prepare import HERE, REPO, SOURCE, git


def read(name):
    return json.loads((HERE / name).read_bytes())


class ConcurrentTests(unittest.TestCase):
    def test_one_new_file_and_no_design_change(self):
        data = read("combined/concurrent.json")
        self.assertEqual(data["prior"], combine.BASE)
        base = data["base"]
        self.assertEqual(git(REPO, "rev-parse", base + ":src"), SOURCE)
        changes = git(REPO, "diff", "--name-status", combine.BASE, base,
                      "--", "src", "sw", "test", "verif")
        self.assertEqual(changes, "A\tsw/tests/test_together.py")
        self.assertEqual(git(REPO, "rev-parse", base + ":sw/tests/test_together.py"), data["test_blob"])

    def test_each_clock_count_and_verilog_identity(self):
        data = read("combined/concurrent.json")
        rows = Counter(("tests/test_together.py::" + test, 1, clocks) for test, clocks in data["cases"].items())
        self.assertEqual(summary(rows), data["replay"])
        self.assertEqual(len(rows), 10)
        self.assertEqual(data["replay"]["clocks"], 197881)
        self.assertRegex(data["stream_manifest_sha256"], "^[0-9a-f]{64}$")
        binaries = {key: entry["frozen_model"]["binary_sha256"]
                    for key, entry in read("software.json")["trials"].items()}
        for trial, folder in (("rxfast", "extension"), ("crcseed", "revision"), ("combined", "combined")):
            binaries[trial] = read(folder + "/checks.json")["frozen_suite"]["binary_sha256"]
        self.assertEqual(len(set(binaries.values())), 8)
        self.assertEqual(data["trials"], {
            trial: dict(binary_sha256=binary, frozen_differences=0, model_and_rtl_passed=len(rows))
            for trial, binary in binaries.items()
        })


if __name__ == "__main__":
    unittest.main()
