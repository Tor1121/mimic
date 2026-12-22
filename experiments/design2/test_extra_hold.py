"""No provisional measurement earns a place in the table of complete checks."""
from copy import deepcopy
import unittest

from reserve import decision


class FullRoute(unittest.TestCase):
    def setUp(self):
        self.here = decision.HERE
        self.folder = self.here / "combined"
        book = self.here.parents[2] / "docs/codex-experiment-2.md"
        self.lines = book.read_text().split("### Measured cost of the extra hold margin")[1].split("\n## ")[0].splitlines()

    def test_every_published_route(self):
        files = sorted(self.folder.glob("joined-*.json"))
        self.assertTrue(files)
        for file in files:
            record = decision.read(file)
            q = record["request"]
            self.assertEqual(file.name, f"joined-{q}.json")
            delta = decision.verify(record)
            self.assertTrue(decision.timing(record["setup_ns"], record["hold_ns"]))
            metrics = (f"| {q}% | {record['cells']:,} | {record['area_um2']:,} | {record['wire_um']:,} "
                       f"| {record['setup_ns']:+.6f} | {record['hold_ns']:+.6f} | {record['VPWR_mV']:.6f} "
                       f"| {record['VGND_mV']:.6f} | `{record['nl_sha256'][:12]}` |")
            change = (f"| {q}% | {delta['cells']:+,} | {delta['area_um2']:+,} | {delta['wire_um']:+,} "
                      f"| {delta['setup_ns']:+.6f} | {delta['hold_ns']:+.6f} |")
            c = record["checks"]
            checks = (f"| [{q}%](../experiments/design2/reserve/combined/{file.name}) "
                      f"| {record['initial']:g}% | {record['compare']['positions_checked']:,} "
                      f"| {record['compare']['pins_checked']} | {c['magic_inside']:,} | {c['magic_outside']} "
                      f"| {c['overlap_entries']} | {c['latches']:,} | {c['precheck']} | {c['routed_gate']} |")
            for row in (metrics, change, checks):
                self.assertEqual(self.lines.count(row), 1, row)
            previous = self.here / f"repeat-{q}.json"
            if previous.exists():
                visits = decision.read(previous)
                for tag, run in visits.items():
                    if not isinstance(run, dict) or "route" not in run:
                        continue
                    with self.subTest(q=q, run=tag):
                        self.assertEqual(run["nl_sha256"], record["nl_sha256"])
                        for k, value in run["route"].items():
                            self.assertEqual(value, record[k + "_mV" if k in ("VPWR", "VGND") else k])

    def test_reject_incomplete_evidence_even_when_timing_agrees(self):
        record = decision.read(self.folder / "joined-47.json")
        for group, key, wrong in [
                ("drc_report", "boxes", 0), ("drc_report", "def_sha256", "f" * 64),
                ("compare", "pins_checked", 0), ("compare", "positions_checked", 0),
                ("grid_recheck", "VGND", 1), ("grid_recheck", "sdc_sha256", "f" * 64),
                ("checks", "routed_gate", 63), ("change", "wire_um", 0)]:
            with self.subTest(group=group, key=key):
                changed = deepcopy(record)
                changed[group][key] = wrong
                with self.assertRaises(ValueError):
                    decision.verify(changed)


if __name__ == "__main__":
    unittest.main()
