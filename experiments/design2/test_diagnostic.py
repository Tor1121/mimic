"""A failed repair must retain all its violations in the diagnostic report."""
from pathlib import Path
import tempfile
import unittest

from diagnostic import check, compare
from measure import KEYS


class Diagnostic(unittest.TestCase):
    def test_check_each_value(self):
        row = dict.fromkeys(KEYS, 0)
        row.update(setup_ns=-0.1, hold_ns=-0.02, hold_fail=2, setup_fail=1)
        probe = {key: row[field] for field, key in KEYS.items()}
        self.assertEqual(compare(probe, row), row)
        for field in row:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                compare(probe, {**row, field: row[field] + 1})

    def test_refuse_an_unrepaired_route_when_repair_succeeded(self):
        with tempfile.TemporaryDirectory() as d:
            run = Path(d)
            step = run / "46-project-repairrouting"
            step.mkdir()
            (step / "state_out.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "Repair succeeded"):
                check(run, run)
