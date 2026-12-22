"""Check the hold margin at the pins that set it, before and after routing."""
import unittest

from reserve import decision, headroom


class Profile(unittest.TestCase):
    def setUp(self):
        def times(a, b, c, d):
            return {pin + "/D": (x, "ff") for pin, x in zip("abcd", [a, b, c, d])}

        self.early = times(.225, .261, .338, .342)
        self.late = times(1.130, 1.150, 1.310, 1.600)
        self.after = times(.411, .330, .310, .300)
        self.setup = times(.979, 1., .770, 1.400)
        self.chosen = {"a/D": "medium", "b/D": "medium"}

    def run_profile(self):
        return headroom.compare(self.early, self.late, self.after, self.setup, self.chosen)

    def test_strict_limits_on_the_printed_slacks(self):
        r = self.run_profile()
        self.assertEqual(r["before"]["hold_below"], [2, 2, 2])
        self.assertEqual(r["after"]["hold_below"], [0, 1, 2])
        self.assertEqual(r["after"]["setup_below"], [0, 2])
        self.assertEqual(r["after"]["delayed_below_guard"], 0)
        self.assertEqual(r["after"]["worst_hold"]["same_pin_other_route_ns"], .342)
        self.assertEqual(r["after"]["worst_hold"]["delay"], None)
        self.assertEqual(r["after"]["worst_setup"]["same_pin_other_route_ns"], 1.310)
        self.assertEqual(len(r["both_limits"]), 2)
        self.assertEqual(r["both_limits"][0]["after_ns"], [.411, .979])
        self.assertEqual(r["both_limits"][1]["before_ns"], [.261, 1.150])

    def test_do_not_guess_a_time_outside_the_report(self):
        self.after.pop("a/D")
        self.early.pop("d/D")
        r = self.run_profile()
        self.assertEqual(r["both_limits"][0]["after_ns"], [None, .979])
        self.assertIsNone(r["after"]["worst_hold"]["same_pin_other_route_ns"])

    def test_must_follow_the_same_cell_and_the_two_delay_choices(self):
        self.after["a/D"] = (.411, "other")
        with self.assertRaises(ValueError):
            self.run_profile()
        self.after["a/D"] = (.411, "ff")
        self.chosen["b/D"] = "short"
        with self.assertRaises(ValueError):
            self.run_profile()

    def test_a_selected_pin_can_set_the_new_limit(self):
        self.after["b/D"] = (.298, "ff")
        r = self.run_profile()
        self.assertEqual(r["after"]["hold_below"], [1, 2, 3])
        self.assertEqual(r["after"]["delayed_below_guard"], 1)
        self.assertEqual(r["after"]["worst_hold"]["delay"], "medium")
        self.assertEqual(r["after"]["worst_hold"]["same_pin_other_route_ns"], .261)



class RealPaths(unittest.TestCase):
    def test_each_count_and_timing_report(self):
        root = decision.HERE
        notebook = (root.parents[2] / "docs/codex-experiment-2.md").read_text().splitlines()
        plans = {r["request"]: r for r in decision.read(root / "paired.json")}
        risks = {r["request"]: r["cases"][-1]["rejected"] for r in decision.read(root / "overlap.json")}
        files = sorted(root.glob("paths-*.json"))
        self.assertTrue(files)
        for file in files:
            r = decision.read(file)
            q = r["request"]
            with self.subTest(request=q):
                self.assertEqual(file.name, f"paths-{q}.json")
                self.assertEqual(tuple(r["hold_limits_ns"]), headroom.HOLD)
                self.assertEqual(tuple(r["setup_limits_ns"]), headroom.SETUP)
                plan, old, new = plans[q], r["before"], r["after"]
                base = decision.baseline(q)
                route = decision.read(root / f"combined/joined-{q}.json")
                self.assertEqual(old["report_hashes"], plan["report_hashes"])
                self.assertEqual(old["hold_below"][0], plan["below_target"])
                self.assertEqual(old["delayed_below_guard"], old["hold_below"][-1])
                self.assertEqual(new["hold_below"][0], route["remaining_below_target"])
                for part, ref in ((old, base), (new, route)):
                    self.assertEqual(part["nl_sha256"], ref["nl_sha256"])
                    self.assertEqual(len(set(part["report_hashes"])), 2)
                    for h in part["report_hashes"]:
                        self.assertRegex(h, "^[a-f0-9]{64}$")
                    for field in ("setup", "hold"):
                        slack = part["worst_" + field]["slack_ns"]
                        self.assertAlmostEqual(slack, ref[field + "_ns"], delta=0.000001)
                        self.assertEqual(part[field + "_below"], sorted(part[field + "_below"]))
                    self.assertEqual(part["setup_below"][0], 0)
                    self.assertLessEqual(part["delayed_below_guard"], part["hold_below"][-1])
                for field in ("setup", "hold"):
                    w = new["worst_" + field]
                    self.assertEqual(w["delay"], route["worst_" + field]["delay"])
                    self.assertTrue(w["pin"].endswith("/" + route["worst_" + field]["pin"]))
                actual = {x["pin"]: x["before_ns"] for x in r["both_limits"]}
                self.assertEqual(actual, {x["pin"]: [x["hold_ns"], x["setup_ns"]] for x in risks[q]})
                a, b, c = new["hold_below"]
                row = (f"| [{q}%](../experiments/design2/reserve/{file.name}) | {old['hold_below'][0]} "
                       f"| {a} | {b} | {c} | {new['delayed_below_guard']} | {old['setup_below'][1]} "
                       f"| {new['setup_below'][1]} |")
                self.assertEqual(notebook.count(row), 1, row)
                for pin in r["both_limits"]:
                    th, ts = pin["before_ns"]
                    h, s = pin["after_ns"]
                    line = f"| `{pin['pin']}` | {th:+.6f} | {h:+.6f} | {ts:+.6f} | {s:+.6f} |"
                    self.assertEqual(notebook.count(line), 1, line)

if __name__ == "__main__":
    unittest.main()
