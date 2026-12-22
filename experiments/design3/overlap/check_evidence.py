# SPDX-License-Identifier: Apache-2.0
"""Reconstruct observations from the exact bytes sent to the offline viewer."""
from bisect import bisect_right
from hashlib import sha256
import json

from evidence import capture
from traffic import MODES


def test_public_trace():
    validate(capture())


def validate(trace):
    raw = json.dumps(trace, separators=(",", ":"), ensure_ascii=False).encode()
    assert len(raw) < 70*1024
    data = json.loads(raw)
    period = data["period_ps"]
    clocks = data["clocks"]
    assert (period, clocks) == (20834, 4344)
    assert set(data["controls"]) == set(MODES) - {"both"}
    packets = data["packets"]
    assert all(p["hex"] == p["expected"] and p["start_ps"] < p["end_ps"] for p in packets)
    assert [p["name"] for p in packets if p["lane"] == "usb"] == [
        "IN", "DATA0", "ACK", "IN", "NAK"]
    facts = data["facts"]
    assert facts["ACK"] and not data["controls"]["bad_ack"]["ACK"]
    assert data["controls"]["bad_ethernet"]["RX_good"] is False
    assert not data["controls"]["bad_usb"]["USB_enable"]
    for name, signal in data["signals"].items():
        times = [t for t, v in signal]
        assert times[0] == 0 and times[-1] < period*clocks
        assert all(b > a for a, b in zip(times, times[1:]))
        samples = bytes(signal[bisect_right(times, n*period)-1][1] for n in range(clocks))
        if name == "go":
            assert samples.count(1) == 8
        elif name in ("usb", "tx"):
            if name == "usb":
                samples = bytes(x if x & 4 else 2 for x in samples)
                assert sum(bool(x & 4) for x in samples) == 476
            key = name.upper() + "_output_sha256"
            alone = "ethernet" if name == "tx" else "usb"
            digest = sha256(samples).hexdigest()
            assert digest == facts[key] == data["controls"][alone][key]
    print(len(raw), "JSON bytes with", len(packets), "decoded packets")
