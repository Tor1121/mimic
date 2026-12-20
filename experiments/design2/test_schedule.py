"""Check the transfer arithmetic separately from the formal runs."""
import hashlib
import importlib.util
import json
from pathlib import Path
import unittest


LAB = Path(__file__).resolve().parent
HERE = LAB / "schedule"
SPEC = importlib.util.spec_from_file_location("windows", HERE / "windows.py")
windows = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(windows)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


class MemorySchedule(unittest.TestCase):
    def test_all_shared_addresses(self):
        record = read(HERE / "results.json")
        actual = list(windows.shared())
        self.assertEqual(len(actual), 125250)
        self.assertEqual(record["overlaps"], len(actual))
        self.assertEqual(min(actual)._asdict(), record["bound"])
        self.assertEqual(min(actual), (18608, 763, 760, 499, 38459, 57067))
        i = 0
        for words in range(36, 764):
            for address in range(1024 - words, 761):
                item = actual[i]
                i += 1
                self.assertEqual((item.words, item.address), (words, address))
                self.assertEqual(item.tx_index, address + words - 1024)
                self.assertEqual(item.lead, item.first_write - item.last_read)
                # Even if all the receive credit is spent at once, the
                # preceding clock cannot have paid for this many pushes.
                need = 47 * (16 * (address + 1) - 32)
                self.assertLess(10 * (item.first_write - 1) + 101, need)
                self.assertGreaterEqual(10 * item.first_write + 101, need)
        self.assertEqual(i, len(actual))

    def test_send_limits_and_an_unsafe_head_start(self):
        self.assertEqual(windows.send_bound(0), 31)
        self.assertEqual(windows.send_bound(1), 31 + 82)
        for index in range(2, 763):
            self.assertEqual(windows.send_bound(index) - windows.send_bound(index - 1), 77)
        # If reception can begin arbitrarily early, even the first
        # shared address can be lost. Check the guard is meaningful.
        self.assertLess(windows.receive_bound(261) - 20000, windows.send_bound(0))

    def test_proofs_use_the_program_and_stream_under_review(self):
        data = read(HERE / "results.json")
        for name, digest in data["files"].items():
            self.assertEqual(sha(HERE / name), digest)
        for name, digest in data["common"].items():
            self.assertEqual(sha(LAB / name), digest)
        self.assertEqual(data["cadence"], sha(LAB / "paced48/formal/pace_check.v"))
        self.assertEqual(data["program_image"], read(LAB / "paced48/proof.json")["image_sha256"])
        self.assertEqual(data["candidate_src"], read(LAB / "results/routed-40.json")["src"])
        self.assertEqual(data["frozen_src"], read(LAB / "reserve/results/guard330-40.json")["selection"]["src"])
        self.assertEqual(data["same_schedule_bits"], 236)
        self.assertEqual(data["solvers"], ["z3", "yices-smt2"])
        proof = data["proofs"]
        for key in ("reads", "reserve", "hold"):
            self.assertEqual(proof[key], "proved")
        self.assertEqual(sorted(pair[1] for pair in proof["limits"]), [18, 42, 100, 177, 330])
        for key, step in [("missing", 5), ("fast", 24), ("late", 330)]:
            self.assertEqual([row[1] for row in proof[key]], [step])


if __name__ == "__main__":
    unittest.main()
