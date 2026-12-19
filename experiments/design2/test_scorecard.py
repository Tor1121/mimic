"""Only complete, checked routes can pass the physical comparison."""
import json
import unittest

from scorecard import HERE, blockers, check_identity, costs, design, margins, source


class Qualification(unittest.TestCase):
    def setUp(self):
        results = HERE / "results"
        self.route = json.loads((results / "match-40.json").read_text())
        self.base = json.loads((results / "base-40.json").read_text())

    def test_same_density(self):
        self.assertEqual(costs(self.route, self.base),
                         dict(cells=275, area_um2=2036, macro_um2=0, wire_um=197531))
        with self.assertRaisesRegex(ValueError, "densities"):
            costs(self.route, dict(self.base, request=47))

    def test_apply_thresholds_before_rounding(self):
        self.assertEqual(blockers(self.route), ["setup_ns"])
        passing = dict(self.route, setup_ns=0.50, hold_ns=0.15)
        self.assertEqual(blockers(passing), [])
        self.assertEqual(blockers(dict(passing, setup_ns=0.4999999)), ["setup_ns"])
        self.assertEqual(blockers(dict(passing, hold_ns=0.1499999)), ["hold_ns"])
        self.assertEqual(blockers(dict(passing, hold_ns=float("nan"))), ["hold_ns"])
        self.assertEqual(blockers(dict(passing, setup_ns=float("inf"))), ["setup_ns"])
        for key in ("setup_ns", "hold_ns"):
            self.assertIn(key, blockers(dict(self.route, **{key: -0.00001})))
        self.assertTrue(blockers(dict(passing, scope="diagnostic_through_ir")))
        self.assertTrue(blockers(dict(passing, VGND_connected=False)))
        self.assertTrue(blockers(dict(passing, antenna_pins=1)))
        self.assertTrue(blockers(dict(passing, fanout=1)))

    def test_pin_tests_and_memory_exception(self):
        for field, value in (("routed_gate", 58), ("original_pin_list_sha256", "0" * 64),
                             ("magic_outside", 1), ("magic_inside", 0), ("supply_stripes", 0),
                             ("equivalent_one", False), ("precheck", 9)):
            with self.subTest(field=field):
                checks = dict(self.route["checks"], **{field: value})
                self.assertTrue(blockers(dict(self.route, setup_ns=0.6, checks=checks)))

    def test_blank_drc_is_not_evidence(self):
        checks = dict(self.route["checks"], magic_inside=0)
        blank = dict(self.route, checks=checks, magic__drc_error__count=0)
        self.assertIn("memory geometry", blockers(blank))

    def test_magic_repeat_must_match_both_inputs(self):
        row = json.loads((HERE / "results/match-48.json").read_text())
        self.assertEqual(blockers(row), ["hold_ns"])
        self.assertIn("magic_repeat", row)
        for key, value in [("gds_sha256", "a" * 64), ("def_sha256", "b" * 64),
                           ("same_command", False), ("same_settings", False),
                           ("count", 0), ("repeat_status", 1), ("report_sha256", "")]:
            with self.subTest(key=key):
                bad = dict(row["magic_repeat"], **{key: value})
                self.assertIn("unverified Magic rerun", blockers(dict(row, magic_repeat=bad)))

    def test_three_matching_builds_needed(self):
        low = dict(self.route, setup_ns=0.77)
        middle = dict(low, request=47, setup_ns=0.51)
        high = dict(low, request=48, hold_ns=0.16)
        self.assertEqual(margins([low, middle, high]), (0.51, 0.16))
        self.assertIsNone(margins([self.route, middle, high]))
        self.assertIsNone(margins([low, middle, dict(high, hold_ns=0.1499999)]))
        self.assertIsNone(margins([low, middle, dict(high, fanout=1)]))
        for bad in ([low, high], [low, high, high], [low, middle, dict(high, src=source("queue"))]):
            with self.assertRaises(ValueError):
                margins(bad)
        self.assertIn("routed pin tests", blockers(dict(low, src=source("rxfast"))))
        self.assertIn("unconnected pins", blockers(dict(low, disconnected=2)))

    def test_combination_must_have_its_own_checks(self):
        # Reuse a complete record as a test fixture only. Check every
        # extra pin test and the identity of the combined design.
        checks = dict(self.route["checks"], routed_gate=64)
        full = dict(self.route, setup_ns=0.50, hold_ns=0.15, checks=checks,
                    src=source("combined"), staged_tree=design("combined")["staged_tree"])
        self.assertEqual(blockers(full), [])
        for count in range(58, 64):
            self.assertIn("routed pin tests", blockers(dict(full, checks=dict(checks, routed_gate=count))))
        with self.assertRaisesRegex(ValueError, "layout scripts"):
            check_identity(dict(full, staged_tree="0" * 40), "combined", 40)
        self.assertTrue(blockers(dict(full, checks=dict(checks, supply_stripes=21))))

    def test_same_src_different_repair(self):
        full = dict(request=40, src=source("rxfast"),
                    staged_tree=design("rxfast")["staged_tree"])
        self.assertEqual(full["src"], source("rxmargin"))
        with self.assertRaisesRegex(ValueError, "layout scripts"):
            check_identity(full, "rxmargin", 40)
        with self.assertRaisesRegex(ValueError, "layout scripts"):
            check_identity(dict(request=40, src=source("rxmargin")), "rxmargin", 40)
        fixed = dict(full, staged_tree=design("rxmargin")["staged_tree"])
        check_identity(fixed, "rxmargin", 40)
        with self.assertRaisesRegex(ValueError, "hardware"):
            check_identity(fixed, "queuemargin", 40)

    def test_diagnostic_cannot_qualify(self):
        self.assertIn("complete GDS build", blockers(dict(self.route, diagnostic={})))
        self.assertIn("complete GDS build", blockers(dict(self.route, stopped_at="routing")))

    def test_all_source_ids(self):
        for path in (HERE / "results").glob("*.json"):
            trial, density = path.stem.rsplit("-", 1)
            if trial != "base":
                row = json.loads(path.read_text())
                check_identity(row, trial, int(density))
                self.assertEqual(row["request"], int(density))
                if "diagnostic" in row:
                    self.assertTrue(blockers(row))


if __name__ == "__main__":
    unittest.main()
