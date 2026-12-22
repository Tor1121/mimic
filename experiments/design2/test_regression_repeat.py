"""Check the comparison with the original software and program proofs."""
import json
import unittest

from prepare import HERE, REPO, git
import review


def read(name):
    return json.loads((HERE / "combined" / (name + ".json")).read_bytes())


class LatestChecks(unittest.TestCase):
    def setUp(self):
        self.prior = read("checks")
        self.now = read("current-checks")
        self.software = read("current-replay")

    def test_same_circuit_and_workloads(self):
        review.build(self.software)
        for key in ("base", "tested_tree", "source", "patch_sha256"):
            self.assertEqual(self.now[key], self.software[key])
        changed = git(REPO, "diff", "--name-only", self.prior["staged_tree"],
                      self.now["tested_tree"], "--", "src", "sw/mimic", "test", "verif/heldout",
                      "verif/formal", "verif/lockstep", "verif/replay", "verif/oracle")
        self.assertEqual(changed.splitlines(), ["src/librelane_plugin_mimic_repair.py",
                                               "src/mimic_repair.tcl", "verif/replay/README.md"])
        self.assertIs(self.now["lint"], True)
        a, b = self.now["lockstep_ff"], self.now["lockstep_latch"]
        self.assertEqual(a, b)
        self.assertRegex(a["names_sha256"], r"^[a-f0-9]{64}$")
        for field, count in self.prior["lockstep_ff"].items():
            self.assertEqual(a[field], count)
        pins = self.now["pins"]
        for key, previous in (("chip", "chip"), ("additional", "extra_pins"), ("feature", "feature_pins")):
            self.assertEqual(pins[key], self.prior[previous])
        self.assertRegex(pins["names_sha256"], r"^[a-f0-9]{64}$")

    def test_the_same_held_out_clocks_on_both_circuits(self):
        held = self.now["heldout"]
        self.assertEqual(held["paired"], self.software["paired"])
        self.assertEqual(held["paired"]["differences"], 0)
        for key, record in self.prior["heldout"].items():
            self.assertEqual(held[key], record)
        self.assertEqual(held["groups"], 39)
        for k, number in self.prior["heldout_results"].items():
            self.assertEqual(held[k], number)
        self.assertEqual(held["passed"] + held["expected"],
                         sum(held[k]["cases"] for k in ("rounds_1_2", "round_3")))

        self.assertEqual(held["altered_models"], 0)
        page = (REPO / "docs/codex-experiment-2.md").read_text().splitlines()
        for k, title, block in zip(("rounds_1_2", "round_3"), ("1 and 2", "3"), held["groups_by_round"]):
            checks = held[k]
            self.assertEqual(block["passed"] + block["expected"], checks["cases"])
            row = (f"| {title} | {block['groups']} | {block['passed']} | {block['expected']} | "
                   f"{checks['chips']} | {checks['clocks']:,} | 0 |")
            self.assertEqual(page.count(row), 1, row)

    def test_the_same_pico_programs(self):
        pico = self.now["pico"]
        for key, number in self.prior["pico"].items():
            self.assertEqual(pico[key], number)
        self.assertEqual(pico["version"], "1.4.4")
        self.assertEqual(pico["mismatches"], 0)
        self.assertEqual(len(pico["instructions_per_run"]), 3)
        self.assertEqual(sum(pico["instructions_per_run"]), pico["instructions"])

        groups = pico["runs"]
        self.assertEqual([r["cases"] for r in groups], [10000, 3400, 3000])
        for row in groups:
            self.assertEqual(row["cases"], sum(row["endings"].values()))
            self.assertTrue(all(k.startswith("known:") or k in ("limit", "starved", "deadlock")
                                for k in row["endings"]))

        page = (REPO / "docs/codex-experiment-2.md").read_text().splitlines()
        for source, group, count in zip(("Random", "Official examples", "Other examples"),
                                        groups, pico["instructions_per_run"]):
            end = group["endings"]
            cut = sum(n for k, n in end.items() if k.startswith("known:"))
            line = (f"| {source} | {group['cases']:,} | {count:,} | {cut:,} | "
                    f"{end['limit']:,} | {end['starved']} | {end['deadlock']} |")
            self.assertEqual(page.count(line), 1, line)

    def test_each_proof_and_control(self):
        proofs = self.now["formal"]
        self.assertEqual(len(proofs["passed"]), self.prior["formal_tasks"]["pass"])
        self.assertEqual(proofs["counterexamples"], ["check", "mrx_boundary", "sm_boundary"])
        for case in ("mrx48", "mrx_track"):
            self.assertEqual(proofs[case], [case + "_cover", case + "_prove"])
        programs = self.now["programs"]
        self.assertEqual(len(programs["passed"]), self.prior["program_proofs_and_covers"])
        self.assertEqual(len(programs["caught"]), self.prior["program_negative_controls"])
        self.assertIn("can_slot", programs["passed"])
        self.assertCountEqual(programs["caught"], [
            "i2c_nop", "i2c_late", "ow_nop", "ow_late", "spi_nop", "spi_fast", "spi_short",
            "usb_nop", "usb_late", "can_early", "can_late"])
        for name in ("i2c", "ow", "spi", "usb", "can"):
            self.assertIn(name, programs["passed"])
            self.assertIn(name + "_cover", programs["passed"])


if __name__ == "__main__":
    unittest.main()
