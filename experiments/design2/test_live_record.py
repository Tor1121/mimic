"""Check complete packet, access and replay records for one chip with no reset."""
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import unittest

from candidate_a import live_store

DATA = Path(__file__).resolve().parent / "candidate_a"
NOTEBOOK = DATA.parents[2] / "docs/codex-experiment-2.md"


class Continuous(unittest.TestCase):
    def setUp(self):
        self.run = json.loads((DATA / "live.json").read_bytes())

    def test_two_views_of_the_same_packets(self):
        ordinary = json.loads((DATA / "receiver.json").read_bytes())["packets"]
        self.assertEqual(self.run["setting_1"], ordinary)
        self.assertEqual(self.run["setting_2"], ordinary)
        self.assertEqual(self.run["monitor_sha256"], sha256((DATA / "watch_reads.sv").read_bytes()).hexdigest())
        self.assertEqual(self.run["old"], {"frame": 1, "address": 34, "writes": 34})

    def test_regenerate_both_transcripts(self):
        remaining = deque(range(64, 1519))
        sizes = []
        while remaining:
            sizes.append(remaining.popleft())
            if remaining:
                sizes.append(remaining.pop())
        for label, order, record in [("probe", [65, 1518, 64, 1517], self.run["probe"]),
                                     ("sweep", sizes, self.run)]:
            with self.subTest(run=label):
                data = bytearray()
                counts = []
                ptr = 0
                for n in order:
                    data.extend(live_store.pair(n) * 2)
                    for _ in range(4):
                        # The receiver pushes pairs, any tail, and a guard.
                        # For even lengths the tail is empty, but still pushed.
                        pushed = n // 2 + 2
                        read = (n + 1) // 2
                        refresh = int(ptr in range(pushed))
                        counts.append(f"{len(counts)+1} {pushed} {read+1+refresh}\n")
                        ptr = read
                cases = [(n, setting) for n in order for setting in (1, 2)]
                if label == "sweep":
                    self.assertEqual(cases, list(live_store.order()))
                regenerated = live_store.verify(cases, bytes(data), "".join(counts))
                for key, value in regenerated.items():
                    self.assertEqual(record[key], value, key)
                replay = record["replay"]
                self.assertEqual(replay["tests"], 1)
                clocks = replay["clocks"]
                self.assertGreater(clocks, 0)
                tsv = f"check_live.py::test_{label}\t1\t{clocks}\tidentical\n"
                self.assertEqual(replay["replay_sha256"], sha256(tsv.encode()).hexdigest())

    def test_each_count_in_the_notebook(self):
        lines = NOTEBOOK.read_text().splitlines()
        for label, record in [("Four lengths", self.run["probe"]), ("All lengths", self.run)]:
            row = (f"| {label} | {record['frames']:,} | {record['writes']:,} | {record['reads']:,} "
                   f"| {record['refreshes']:,} | {record['replay']['clocks']:,} |")
            self.assertEqual(lines.count(row), 1, row)


if __name__ == "__main__":
    unittest.main()
