"""Do not let a gap, an arbitrary induction state or a duplicate inflate the score."""
import json
from pathlib import Path
import tempfile
import unittest

import evidence as ev


class Evidence(unittest.TestCase):
    def setUp(self):
        self.row = dict(index=2, verdict="review", passed=["read.a.flop"])
        self.controls = {"read.a.flop", "read.b.latch", "mrx"}

    def test_passes_are_not_catches(self):
        for row in (self.row, dict(self.row, undecided=["mrx"]),
                    dict(self.row, bus={"reset": None}), dict(self.row, verdict="timeout")):
            with self.assertRaises(ValueError):
                ev.verdict(row, self.controls)

    def test_require_real_witness(self):
        for name, detail in [("read.b.latch", ""), ("mrx", "timeout"), ("untried", "failure"),
                             ("read.a.flop", "already passed"), ("mrx", "mrx48_props.v:11")]:
            row = dict(self.row, verdict="caught", check=name, detail=detail)
            with self.assertRaises(ValueError):
                ev.verdict(row, self.controls)
        row = dict(self.row, verdict="caught", check="mrx", detail="mrx_props.v:11.5")
        self.assertEqual(ev.verdict(row, self.controls), "standing")
        row["bus"] = {"reset": "reset.sv:24 bad reset"}
        self.assertEqual(ev.verdict(row, self.controls), "standing")
        row = dict(self.row, bus=row["bus"])
        self.assertEqual(ev.verdict(row, self.controls), "new")

    def test_external_pin_and_bus_checks(self):
        for i, bench in [(2, "reset"), (40, "clock"), (91, "preamble"), (92, "preamble")]:
            row = dict(self.row, index=i, bus={bench: f"{bench}.sv:54 clock 40"})
            self.assertEqual(ev.verdict(row, self.controls), "new")
            with self.assertRaises(ValueError):
                ev.verdict(dict(row, index=90), self.controls)
            with self.assertRaises(ValueError):
                ev.verdict(dict(row, bus={bench: "timeout"}), self.controls)

    def test_short_40_mhz_checks(self):
        row = dict(self.row, index=146, bus={"skew": "skew_pins.py:101 delay 2 phase 1 clock 40"})
        self.assertEqual(ev.verdict(row, self.controls), "new")
        for i, value in [(145, row["bus"]["skew"]), (146, "skew.sv:12 clock 4")]:
            with self.assertRaises(ValueError):
                ev.verdict(dict(row, index=i, bus={"skew": value}), self.controls)

    def test_second_standing_failure_cannot_replace_the_first(self):
        row = dict(self.row, verdict="caught", check="mrx", detail="mrx_props.v:20.4")
        extra = dict(verdict="caught", check="read.b.latch", detail="tick 1", passed=[])
        ev.extend(row, extra)
        self.assertEqual(ev.verdict(row, self.controls), "standing")
        self.assertEqual(row["check"], "mrx")
        self.assertEqual(row["additional"], {"read.b.latch": "tick 1"})
        with self.assertRaises(ValueError):
            ev.verdict(row, self.controls - {"read.b.latch"})

    def test_deeper_search_never_counts_as_a_standing_witness(self):
        row = dict(self.row, index=91, undecided=["mrx_track"],
                   deep=dict(detail="mrx_track_props.v:33.13", step=27))
        with self.assertRaises(ValueError):
            ev.verdict(row, self.controls | {"mrx_track"})
        row["bus"] = {"preamble": "preamble.sv:54 clock 40"}
        self.assertEqual(ev.verdict(row, self.controls | {"mrx_track"}), "new")
        row = dict(row, undecided=["mrx48"])
        with self.assertRaises(ValueError):
            ev.verdict(row, self.controls | {"mrx48"})
        row["deep"]["detail"] = "mrx48_props.v:26.13"
        self.assertEqual(ev.verdict(row, self.controls | {"mrx48"}), "new")
        for step in (-1, 128, 99999):
            with self.assertRaises(ValueError):
                ev.verdict(dict(row, deep=dict(row["deep"], step=step)),
                           self.controls | {"mrx48"})

    def test_only_proved_rows(self):
        example = dict(self.row, paired="induction", index=99)
        self.assertEqual(ev.verdict(example, self.controls), "equivalent")
        for change in ({"index": 98}, {"paired": "counterexample"}, {"paired": "unknown"}):
            with self.assertRaises(ValueError):
                ev.verdict(dict(example, **change), self.controls)

    def test_read_the_failed_simulation_again(self):
        record = dict(index=146, check="read.b.latch", detail="cycle 4: mismatch",
                      edit="planted edit", verdict="caught")
        log = ("planted edit\n=== read.b.latch exit 2 ===\nAssertionError: cycle 4: mismatch\n"
               "TESTS=1 PASS=0 FAIL=1 SKIP=0\n")
        ev.witness(record, log)
        for bad in [log.replace("exit 2", "exit 0"), log.replace("mismatch", "timeout"),
                    log.replace("FAIL=1", "FAIL=0"), log.replace("planted", "wrong"),
                    log.replace("AssertionError", "TimeoutError"), log + log]:
            with self.assertRaises(ValueError):
                ev.witness(record, bad)

    def test_missing_control_and_duplicates(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            edits = [(None, None, None, None, s) for s in ("none", "edit")]
            digests = ["gold", "new"]
            zero = dict(index=0, edit="none", mutant_sha256="gold", passed=["x"], verdict="clean")
            one = dict(index=1, edit="edit", mutant_sha256="new", passed=["y"], verdict="review")
            built = "=== compile exit 0 ===\n=== build exit 0 ===\n"
            x = "=== x exit 0 ===\nDONE (PASS, rc=0)\n"
            y = x.replace(" x ", " y ")
            (out / "000.log").write_text("none\n" + built + x)
            (out / "001.log").write_text("edit\n" + built + y)
            (out / "000.json").write_text(json.dumps(zero))
            (out / "001.json").write_text(json.dumps(one))
            with self.assertRaises(ValueError):
                ev.merge(out, {}, edits, digests)
            zero["passed"].append("y")
            (out / "000.json").write_text(json.dumps(zero))
            for extra in ("", y + y, y.replace("PASS", "SKIP")):
                (out / "000.log").write_text("none\n" + built + x + extra)
                with self.assertRaises(ValueError):
                    ev.merge(out, {}, edits, digests)
            (out / "000.log").write_text("none\n" + built + x + y)
            rows = {}
            ev.merge(out, rows, edits, digests)
            with self.assertRaises(ValueError):
                ev.merge(out, rows, edits, digests)
            with self.assertRaises(ValueError):
                ev.merge(out, {}, edits, ["gold", "wrong source"])

    def test_packet_lengths_need_complete_witnesses(self):
        for packet, wanted in [("abc", "3 bytes and a bad FCS"), ("a...c", "did not return")]:
            task = ev.drift.TASK
            detail = f"assert (b'{packet}', False) == (b'ref', True)"
            row = dict(index=146, check=task, detail=detail, edit="planted", verdict="caught")
            log = (f"planted\n=== {task} exit 2 ===\n"
                   "assert await chip.bridge(eth.poll_raw)() == (raw, True)\n"
                   f"AssertionError: {detail}\nTESTS=1 PASS=0 FAIL=1 SKIP=0\n")
            with self.assertRaises(ValueError):
                ev.witness(row.copy(), log.replace("eth.poll_raw", "unrelated"))
            ev.witness(row, log)
            self.assertIn(wanted, row["detail"])


if __name__ == "__main__":
    unittest.main()
