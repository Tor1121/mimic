# SPDX-License-Identifier: Apache-2.0
"""Exercise control report extraction with small synthetic archives."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import control


def archive(path, skip=None, bad=None):
    with zipfile.ZipFile(path, "w") as z:
        for name in control.RUN_FILES + control.OPTIONAL:
            if name != skip:
                z.writestr("build/runs/wokwi/" + name,
                           '{"count":1}' if name != bad else '[]')
        z.writestr("build/src/top.v", "rtl")
        z.writestr("build/src/config_merged.json", "{}")
        z.writestr("build/runs/wokwi/45-openroad-resizertimingpostgrt/asic.odb", "db")
        z.writestr("../unknown", "ignored")


class TestExtract(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.src = self.root / "logs.zip"
        self.dst = self.root / "out"

    def test_subset_only(self):
        archive(self.src)
        result = control.extract(self.src, self.dst)
        for name in control.RUN_FILES + control.OPTIONAL:
            f = self.dst / name
            self.assertEqual(json.loads(f.read_bytes()), {"count": 1})
            self.assertEqual(sha256(f.read_bytes()).hexdigest(), result["digests"][name])
        self.assertEqual(result["digests"]["src/top.v"], sha256(b"rtl").hexdigest())
        self.assertFalse((self.dst / "src/top.v").exists())
        self.assertTrue((self.dst / "src/config_merged.json").is_file())
        self.assertFalse((self.root / "unknown").exists())
        self.assertFalse(list(self.dst.rglob("*.odb")))

    def test_reject_wrong_archive(self):
        archive(self.src)
        with self.assertRaisesRegex(ValueError, "Different input"):
            control.thin(self.src, self.dst)
        self.assertFalse(self.dst.exists())

    def test_reject_missing_step(self):
        archive(self.src, skip=control.RUN_FILES[-2])
        with self.assertRaisesRegex(ValueError, "Missing"):
            control.extract(self.src, self.dst)

    def test_reject_invalid_step(self):
        archive(self.src, bad=control.RUN_FILES[0])
        with self.assertRaisesRegex(ValueError, "JSON object"):
            control.extract(self.src, self.dst)

    def test_reject_ambiguous(self):
        archive(self.src)
        with zipfile.ZipFile(self.src, "a") as z:
            z.writestr("more/runs/wokwi/" + control.RUN_FILES[1], "{}")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            control.extract(self.src, self.dst)


if __name__ == "__main__":
    unittest.main()
