# SPDX-License-Identifier: Apache-2.0
"""Put all four pre-existing timing hypotheses beside the 24 D3Y snapshots."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]
sys.path.insert(0, str(LAB / "interruption"))
from phase import MODES, audit, evaluate, require

CAPTURE = LAB / "pico/measured/2026-12-22/pico-2026-12-22-d3y.txt"
EXPECTED = "744587189b69f72253e6336298e0fdd6b726bdcdd3a2dc48be3409263ac3a028"


def observations():
    raw = CAPTURE.read_bytes()
    require(sha256(raw).hexdigest() == EXPECTED, "Different archived D3Y capture")
    lines = raw.decode("ascii").splitlines()
    require(len(lines) == 94 and lines[0] == "D3Y RP2040 1" and lines[-1] == "D3Y END 092",
            "Incomplete D3Y")
    rows = {}
    for i, line in enumerate(lines[1:-1], 1):
        m = re.fullmatch(f"D3Y {i:03d} ([-a-z0-9]+) ([0-9a-f]{{8}})", line)
        require(m and m[1] not in rows, f"Invalid D3Y row {i}")
        rows[m[1]] = int(m[2], 16)
    return dict(list(rows.items())[:24])


def table():
    old = json.loads((LAB / "interruption/phase.json").read_bytes())
    require(audit() == old, "Changed historical predictions")
    scenarios = {mode: evaluate(mode, 0, 12)[0] for mode in MODES}
    data = observations()
    for mode, predictions in scenarios.items():
        require(list(data) == list(predictions), f"Different labels for {mode}")
    result = ["\t".join(["row", "label", "Pico", *MODES])]
    counts = [0] * len(MODES)
    for i, (name, seen) in enumerate(data.items(), 1):
        require(seen < 1 << 31, "Instability bit set")
        values = [predictions[name] for predictions in scenarios.values()]
        counts = [n + (x != seen) for n, x in zip(counts, values, strict=True)]
        result.append("\t".join([f"{i:03d}", name, *(f"{v:08x}" for v in [seen, *values])]))
    require(dict(zip(MODES, counts, strict=True)) == old["delta_from_retire"], "Different fit")
    return "\n".join(result)


if __name__ == "__main__":
    print(table())
