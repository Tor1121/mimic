# SPDX-License-Identifier: Apache-2.0
"""Export the timed fresh, repeat, fresh pin trace in run-length form."""
from hashlib import sha256
import json
import os

from audit_early import audit
from retry_bench import WINDOW


def capture():
    runs = []

    def record(pins, oe, out):
        word = [pins, oe, out]
        if runs and runs[-1][1:] == word:
            runs[-1][0] += 1
        else:
            runs.append([1] + word)

    receipt = audit(record)
    raw = b"".join(bytes((pins, oe, out)) * n for n, pins, oe, out in runs)
    assert sha256(raw).hexdigest() == receipt["sha256_pads_oe_out"]
    samples = len(raw) // 3
    assert samples == 47_660 + 96_000 + WINDOW
    for i, row in enumerate(receipt["polls"]):
        assert row["sof_enable"] == 47_660 + 48_000 * i
        assert row["in_K"] == row["sof_K"] + 323
        start = row["sof_enable"]
        active = [t for t in range(start, start + WINDOW) if raw[t*3+1] == 60]
        if i == 1:
            assert not active
        else:
            assert active == list(range(*row["both_enabled"]))
    return dict(version=1, clock_hz=48_000_000, samples=samples, runs=runs, **receipt,
                legend=dict(columns=["clocks", "pads_in", "output_enable", "pads_out"],
                            time="Clock zero follows setup. Ranges include start and exclude end.",
                            levels="(pads_in & ~output_enable) | (pads_out & output_enable)",
                            pins={"0": "request", "2": "D-", "3": "D+", "4": "TD+", "5": "TD-"},
                            usb="Read bits 3 and 2. J=2, K=1, SE0=0. Output enable 12 means host driving.",
                            network="Read bits 5 and 4. Output enable 48 means Ethernet driving.",
                            simultaneous="Output enable 60 means both pairs driving.",
                            edges="K means first K. Release means first undriven sample.",
                            ethernet_hex="MAC destination through FCS, excluding the preamble and SFD."))


def test_viewer_trace():
    trace = capture()
    path = os.environ.get("D3_WIRE_TRACE")
    if path:
        with open(path, "x") as file:
            json.dump(trace, file, separators=(",", ":"))
            file.write("\n")


if __name__ == "__main__":
    print(json.dumps(capture(), separators=(",", ":")))
