"""Small negative controls that do not need a layout, credentials or a PDK."""
from collections import Counter
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import audit
import inventory
import record
import report


class Evidence(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name)

    def test_new_citation_changes_the_checklist(self):
        page = self.path / "unlisted-page.md"
        with patch.object(inventory.subprocess, "check_output", return_value=str(page).encode()):
            page.write_text("A calculation")
            old = inventory.inventory()
            number = 10**10 + 42
            page.write_text(f"Build {number}")
            new = inventory.inventory()
            self.assertNotEqual(old, new)
            self.assertIn(f"unlisted-page.md` lines 1 — {number}", new)

    def test_different_source(self):
        repo = {"full_name": "example/repo"}
        run = dict(id=10, repository=repo, head_repository=repo, path=".github/workflows/gds.yaml",
                   status="completed", conclusion="success", head_sha="a"*40)
        with patch.object(record, "git", side_effect=["", "first", "second"]):
            with self.assertRaisesRegex(ValueError, "different src"):
                record.identity(run, repo["full_name"], 10)

    def test_substituted_artifact(self):
        key = dict(run=10, commit="a"*40)
        a = dict(expired=False, workflow_run=dict(id=10, head_sha=key["commit"]),
                 digest="sha256:" + record.digest(b"original"))
        with self.assertRaisesRegex(ValueError, "damaged artifact"):
            record.verify_zip(a, b"replacement", key)

    def test_foreign_worker(self):
        result = dict(key=dict(run=10, src="other"), rows={"Slow SDF pins": [True, "ok"]})
        (self.path / "slow.json").write_text(json.dumps(result))
        with self.assertRaisesRegex(ValueError, "mixed evidence"):
            report.render(dict(key=dict(run=10, src="wanted"), rows={}), self.path)

    def test_wrong_corner(self):
        sdf = "(VOLTAGE 1.080::1.080) (TEMPERATURE 125.000::125.000)"
        audit.verify_corner(sdf, "slow")
        with self.assertRaisesRegex(ValueError, "wrong SDF"):
            audit.verify_corner(sdf, "fast")

    def test_typical_header(self):
        raw = "(VOLTAGE 1.200::1.200) (TEMPERATURE 25.000::25.000)"
        audit.verify_corner(raw, "typ")
        with self.assertRaisesRegex(ValueError, "wrong SDF"):
            audit.verify_corner(raw, "typ", adapted=True)
        filled = "(VOLTAGE 1.200:1.200:1.200) (TEMPERATURE 25.000:25.000:25.000)"
        audit.verify_corner(filled, "typ", adapted=True)

    def test_missing_parasitics(self):
        log = "Found 1 unannotated drivers.\n ena\nFound 0 partially unannotated drivers."
        audit.parasitics(log)
        with self.assertRaisesRegex(ValueError, "unexpected driver"):
            audit.parasitics(log.replace(" ena", " clk"))

    def test_missing_wire(self):
        with self.assertRaisesRegex(ValueError, "missing or duplicate"):
            audit.wire_writes({10: (1, 5)}, Counter(), {})

    def test_skip_fails_replay(self):
        (self.path / "software.xml").write_text("<testsuite><testcase><skipped/></testcase></testsuite>")
        with self.assertRaisesRegex(ValueError, "skipped software"):
            audit.replay(self.path)

    def test_selection_ledger(self):
        with patch.object(audit, "annotate", return_value="checked"), patch.object(
                audit, "CASES", ["test.first", "test.second"]):
            (self.path / "started.txt").write_text("test.first\n")
            (self.path / "passed.txt").write_text("test.first\n")
            xml = ('<testsuite><testcase name="first" sim_time_ns="5"/>'
                   '<testcase name="second"><skipped/></testcase></testsuite>')
            (self.path / "results.xml").write_text(xml)
            self.assertTrue(audit.timed(self.path, "slow")[0])
            (self.path / "passed.txt").write_text("")
            self.assertFalse(audit.timed(self.path, "slow")[0])
            (self.path / "started.txt").write_text("")
            with self.assertRaisesRegex(ValueError, "empty or invalid"):
                audit.timed(self.path, "slow")
