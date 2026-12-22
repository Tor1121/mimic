"""The first unknown on the host wire and the first wrong decision are different events."""
from hashlib import sha256
import json
import unittest

from startup import board_prefix as p


class Prefix(unittest.TestCase):
    def test_each_original_response_bit_including_unused_bits(self):
        self.assertEqual(sha256(p.TABLE.read_bytes()).hexdigest(),
                         "62dc0e8b0d072a01efa3f3e64b3af6e19e6c9be505800cc9fa085e642ca7eb56")
        traces = {}
        for mode, expected in (
            ("open", "b2d4fe501ec3ab6373f20dc480cead82a390066b75cd50b046559c1eb5ef0f7c"),
            ("low", "39b20e3205350abe0285880af90d74cf9990e08a6f4fe8636b0692493860cb29"),
            ("high", "efce6d1f210333644adfa2bb2f27d9994c60d7a8d71caf690d21f3f7d174fccf"),
        ):
            trace = traces[mode] = p.commands(mode)
            text = "".join(b.zfill(40) + "\n" for _, _, _, b in trace)
            self.assertEqual(sha256(text.encode()).hexdigest(), expected)
            self.assertEqual([i for i, _, _, b in trace if "x" in b],
                             {"open": [94, 348, 349], "low": [], "high": [94]}[mode])
        self.assertEqual(len(traces["low"]), 349)
        self.assertEqual(sum(len(b) for _, _, _, b in traces["low"]), 12824)

    def test_what_the_program_actually_used(self):
        for mode in ("open", "low", "high", "driven"):
            trace = p.commands(mode)
            read = lambda i: p.readback(trace[i - 1][-1])
            self.assertEqual(read(94)[0] & 64, 0)
            self.assertEqual(read(94)[1] & 64, 0)
            self.assertEqual(read(348), (2, 0))
            data, unknown = read(349)
            self.assertEqual(data >> 31, int(mode != "open"))
            self.assertEqual(unknown, 0x800003ff if mode == "open" else 0)
            self.assertEqual(read(94)[1], dict(open=0xf8bf, high=0xf8be, low=0, driven=0)[mode])

    def test_each_transfer_and_time_is_required(self):
        trace = p.commands("open")
        log = p.transcript(trace)
        self.assertEqual(log[93:95], ["WIRE 94 187999 3916760749", "SAMPLE 94 9 188020 3917218821"])
        self.assertEqual(log[-1], "FINISH 649142 13524218821")
        p.verify(log, trace)
        for index, col in ((2, 1), (92, 2), (94, 3), (95, 4), (349, 4), (350, 4)):
            wrong = log.copy()
            fields = wrong[index].split()
            fields[col] = fields[col].replace("x", "0") if col == 4 else "0"
            wrong[index] = " ".join(fields)
            with self.subTest(index=index, col=col), self.assertRaises(ValueError):
                p.verify(wrong, trace)
        for bad in (log[:-1], log + log[:1], log + ["FATAL: pin"], log[:93] + log[94:],
                    [s.replace("187999", "187998") for s in log],
                    [s.replace("188020", "188021") for s in log]):
            with self.assertRaises(ValueError):
                p.verify(bad, trace)

    def test_notebook_identifies_the_first_affected_bit_and_each_mask(self):
        note = (p.HERE.parents[2] / "docs/codex-experiment-2.md").read_text()
        text = note.split("### Which SPI bit was unknown first?")[1].split("\n## ")[0]
        rows = [line for line in text.splitlines() if line.startswith("| ")][2:]
        trace = p.commands("open")
        reads = [(i, b) for i, _, _, b in trace if "x" in b]
        self.assertEqual(len(rows), len(reads))
        for (i, bits), row in zip(reads, rows):
            address = {94: "PINS", 348: "MRX_CLOCK", 349: "STREAM_RX"}[i]
            status = int("".join("1" if c == "x" else "0" for c in bits[:8]), 2)
            value, mask = p.readback(bits)
            self.assertTrue(row.startswith(
                f"| {i} | `{address}` | `0x{status:02x}` | `0x{mask:08x}` | "))
            if i == 349:
                self.assertIn(f"`0x{value:08x}`", row)
        observations = p.transcript(trace)
        _, seq, edge, _ = observations[93].split()
        _, i, bit, rise, sample = observations[94].split()
        self.assertEqual(i, seq)
        plain = " ".join(text.split())
        self.assertIn(f"rise {int(edge):,}", plain)
        self.assertIn(f"at {int(sample)/1000:,.3f} ns, after rise {int(rise):,}", plain)
        self.assertIn(f"bit {bit} of transfer {seq}", plain)
        self.assertIn(f"{sum(len(t[-1]) for t in trace):,} SPI clocks", plain)

    def test_require_all_controls_for_each_layout(self):
        rows = (p.HERE / "board-runs.tsv").read_text().splitlines()
        names = set()
        for row in rows:
            relative, digest = row.split("\t")
            self.assertNotIn(relative, names)
            names.add(relative)
            source = json.loads((p.HERE.parent / relative).read_bytes())
            nl = source["nl_sha256"]
            expected = p.expected_log(nl)
            self.assertEqual(p.audit(expected, nl), digest)
            for wrong in (expected[:-1], expected[1:], expected + expected[:1],
                          expected[:3] + ["FATAL: X"] + expected[3:]):
                with self.assertRaises(ValueError):
                    p.audit(wrong, nl)
        self.assertIn("results/routed-40.json", names)


if __name__ == "__main__":
    unittest.main()
