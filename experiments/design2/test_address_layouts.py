"""Recreate the pin signatures and check all three control and candidate pairs."""
import json
from pathlib import Path
import unittest

from candidate_a import address_records


HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads((HERE / path).read_bytes())


class AddressLayouts(unittest.TestCase):
    def setUp(self):
        self.results = read("candidate_a/endpoints.json")

    def test_each_control_has_a_candidate_at_the_same_density(self):
        routes = self.results["layouts"]
        self.assertEqual(set(routes), {"40", "47", "48"})
        for q, pair in routes.items():
            control = read(f"results/base-{q}.json")
            trial = read(f"reserve/combined/joined-{q}.json")
            self.assertEqual(pair, dict(main=control["nl_sha256"], candidate=trial["nl_sha256"]))
            self.assertNotEqual(pair["main"], pair["candidate"])
            self.assertEqual(trial["selection"]["src"], read("candidate_a/identity.json")["src"])
        for which, tests, clocks in [("main", 5, 885770), ("candidate", 7, 1328547)]:
            replay = self.results[which]
            self.assertEqual((replay["tests"], replay["chips"], replay["clocks"]),
                             (tests, tests - 1, clocks))
            self.assertRegex(replay["sha256"], "^[a-f0-9]{64}$")

    def test_same_requests_and_all_edges_of_each_reply(self):
        pins = self.results["pins"]
        self.assertEqual([row["program"] for row in pins], ["poll", "three", "two"])
        page = (HERE.parents[1] / "docs/codex-experiment-2.md").read_text().splitlines()
        for row, spi in zip(pins, (39, 79, 37)):
            pg = row["program"]
            phase = 1 if pg == "poll" else None
            self.assertEqual(row["first_sample_phase"], phase)
            digest, counts = address_records.reference(pg, phase)
            self.assertEqual((digest, counts), (row["waveform_sha256"], row["counts"]))
            self.assertEqual(row["clocks"], 32768 + 128*24*6*24 + 23)
            self.assertEqual(row["spi"], spi)
            words = address_records.WORDS[pg]
            self.assertEqual(row["instructions"], words)
            self.assertRegex(row["setup_sha256"], "^[a-f0-9]{64}$")
            replies = [counts.get(f"endpoint_2_edge_{e}", 0) for e in (5, 7, 8, 9)]
            missed = 576 - sum(replies)
            self.assertEqual(counts["no_reply"], 120*24*6 + missed)
            self.assertEqual(counts["endpoint_1_edge_5"], 576)
            line = (f"| `{pg}` | {len(words)} | {sum(words)} | {spi} | "
                    + " | ".join(map(str, [*replies, missed])) + " |")
            self.assertEqual(page.count(line), 1, line)


if __name__ == "__main__":
    unittest.main()
