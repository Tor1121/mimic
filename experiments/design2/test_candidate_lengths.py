"""Recover the expected byte stream, its digest and all clock counts on the page."""
from hashlib import sha256
import json
from pathlib import Path
import unittest
import zlib

from candidate_a import lengths


HERE = Path(__file__).resolve().parent


class ReceiverRecords(unittest.TestCase):
    def test_all_lengths_and_flags_belong_to_one_recording(self):
        result = json.loads((HERE / "candidate_a/receiver.json").read_bytes())["packets"]
        digest = sha256()
        counts = [0, 0]
        for n in range(64, 1519):
            raw = lengths.frame(n)
            bad = lengths.bad_frame(raw)
            self.assertEqual(sum((a ^ b).bit_count() for a, b in zip(raw, bad)), 1)
            counts[int(bad[-4:] != raw[-4:])] += 1
            for packet in (bad, raw):
                valid = zlib.crc32(packet) == 0x2144df1c
                self.assertEqual(valid, packet == raw)
                digest.update(n.to_bytes(2, "little") + bytes([valid]) + packet)
        self.assertEqual(result, dict(
            first=64, last=1518, lengths=1455, accepted=1455, rejected=1455,
            received_bytes=sum(range(64, 1519))*2, flipped_data=counts[0], flipped_fcs=counts[1],
            sha256=digest.hexdigest()))

    def test_clocks_and_case_counts(self):
        result = json.loads((HERE / "candidate_a/receiver.json").read_bytes())
        text = (HERE.parents[1] / "docs/codex-experiment-2.md").read_text()
        self.assertEqual(set(result["sweep"]), {"main40", "follow48"})
        self.assertEqual(set(result["spi"]), {"main40", "off40", "fixed48", "follow48"})
        for group, title in (("sweep", "Length sweep"), ("spi", "Recovery and controls")):
            for mode, data in result[group].items():
                n = data["tests"]
                expected = {"main40": 4, "off40": 8, "fixed48": 8, "follow48": 5}
                self.assertEqual(n, 1455 if group == "sweep" else expected[mode])
                self.assertGreater(data["clocks"], n)
                self.assertRegex(data["replay_sha256"], r"^[0-9a-f]{64}$")
                row = f"| {title} | `{mode}` | {n:,} | {data['clocks']:,} |"
                self.assertEqual(text.splitlines().count(row), 1, row)


if __name__ == "__main__":
    unittest.main()
