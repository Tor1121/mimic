"""Separate the cost of the hold pass from the whole change at each density."""
from pathlib import Path
import unittest

from reserve import decision


LAB = Path(__file__).resolve().parent


class CandidateCost(unittest.TestCase):
    def test_same_density_and_measured_endpoints(self):
        page = (LAB.parents[1] / "docs/codex-experiment-2.md").read_text()
        pins = decision.read(LAB / "candidate_a/endpoints.json")["layouts"]
        src = decision.read(LAB / "candidate_a/identity.json")["src"]
        rows = []
        for q in (40, 47, 48):
            base = decision.read(LAB / f"results/base-{q}.json")
            full = decision.read(LAB / f"reserve/combined/joined-{q}.json")
            cost = decision.verify(full)
            rows.append(full)
            self.assertEqual(full["request"], q)
            self.assertEqual(base["initial"], full["initial"])
            self.assertEqual(pins[str(q)], dict(main=base["nl_sha256"], candidate=full["nl_sha256"]))
            self.assertEqual(full["selection"]["src"], src)
            total = {k: full[k] - base[k] for k in decision.COST}
            for key in decision.COST:
                change = decision.baseline(q)[key] - base[key]
                self.assertAlmostEqual(total[key], change + cost[key])
            row = (f"| [{q}% request](../experiments/design2/results/base-{q}.json) | "
                   f"{total['cells']:+,} | {total['area_um2']:+,} | {total['wire_um']:+,} | "
                   f"{total['setup_ns']:+.6f} | {total['hold_ns']:+.6f} |")
            self.assertEqual(page.splitlines().count(row), 1, row)
            if q == 47:
                self.assertIn(f"{total['area_um2']/base['area_um2']:.2%} more cell area", page)
                self.assertIn(f"{total['wire_um']/base['wire_um']:.2%} more wire", " ".join(page.split()))
        best = decision.choose(rows)
        self.assertEqual(best["request"], 47)
        for key, name in (("setup_ns", "setup"), ("hold_ns", "hold")):
            self.assertIn(f"{best[key]:+.6f} ns", page)
            weakest = min(rows, key=lambda r: r[key])
            self.assertEqual(weakest["request"], 48, name)
            self.assertIn(f"{weakest[key]:+.6f} ns", page)


if __name__ == "__main__":
    unittest.main()
