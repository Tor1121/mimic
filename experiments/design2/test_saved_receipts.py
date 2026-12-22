"""Tie each complete saved-verdict poll and both short X controls to a route."""
import json
from pathlib import Path
import re
import unittest

HERE = Path(__file__).resolve().parent
START = HERE / "startup"


def audit(records, text):
    parts = text.split("### ")
    labels = ["RTL 40", "RTL 48", *[r["layout"] for r in records]]
    if parts.pop(0) or labels != [part.splitlines()[0] for part in parts]:
        raise ValueError("missing or out-of-order run")
    for label, part in zip(labels, parts):
        gate = not label.startswith("RTL")
        fast = label != "RTL 40"
        netlist = json.loads((HERE / label).read_bytes())["nl_sha256"] if gate else "RTL"
        half = 10417 if fast else 12500
        pulse = (2 * 150 - 1) * half + 100
        finish = 2079686360 if fast else 2062925873
        rises = (finish + half) // (2 * half)
        state = 5534 if gate else 60
        commands = ("a37ea9fe262b9fa8312361808808a18f9f77c35eb08ce3b210ccd195fb2c134a" if fast
                    else "95d53c98c6882bcccc2f20b8965bcf168478e9184ec50eb863f132cd95d990cb")
        expected = [label, f"Netlist {netlist}", f"Commands {commands}"]
        for fault in ("pin", "state"):
            expected += [f"FATAL: unknown {fault} after rise 150", f"Time: {pulse}  Scope: saved_crc"]
        for n, valid in ((65, 1), (64, 1), (65, 0)):
            count = (n + 1) // 2
            expected += [f"PACKET bytes={n} ok={valid} poll={7+count} writes=34 reads={2+count}"]
        expected += [f"PASS saved bit rises={rises} transfers={243 if fast else 241} state={state}",
                     f"$finish called at {finish} (1ps)"]
        lines = [re.sub(r"^(FATAL: )?last_pins[.]sv:[0-9]+: ", r"\1", line.strip())
                 for line in part.splitlines()]
        if lines != expected:
            raise ValueError(f"unexpected saved verdict run on {label}")


class SavedReceipts(unittest.TestCase):
    def test_every_route(self):
        rows = json.loads((START / "receipts.json").read_bytes())
        text = (START / "saved.txt").read_text()
        audit(rows, text)
        for word, replacement in ((rows[0]["nl_sha256"], rows[1]["nl_sha256"]),
                                  ("3114783", "3115000"), ("FATAL:", "PASS:"),
                                  ("poll=39", "poll=40"), ("ok=0", "ok=1"),
                                  ("reads=35", "reads=36"), ("state=5534", "state=60")):
            with self.subTest(word=word), self.assertRaises(ValueError):
                audit(rows, text.replace(word, replacement, 1))


if __name__ == "__main__":
    unittest.main()
