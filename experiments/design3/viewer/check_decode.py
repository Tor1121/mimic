# SPDX-License-Identifier: Apache-2.0
"""Tamper with plausible samples, update their digest and require rejection."""
from hashlib import sha256
import json
from pathlib import Path
import re
import pytest
from decode import decode, simultaneous
from build import build

HTML = Path(__file__).resolve().parent / "mimic.html"


def capture():
    return json.loads(re.search(r"^const trace=(.*);$", HTML.read_text(), re.M)[1])


def test_round_trip(tmp_path):
    path = tmp_path / "trace.json"
    path.write_text(json.dumps(capture()))
    second = tmp_path / "three.json"
    second.write_text(json.dumps(three()))
    assert build(path, second) == HTML.read_text()


@pytest.mark.parametrize("offset,field,mask", [
    (0, 1, 12), (47666, 2, 12), (48129+80, 0, 12), (48548, 1, 12),
    (48561+2053, 2, 48), (51618, 2, 48), (96631, 1, 48), (144565+704, 2, 48),
])
def test_reject_damaged_recording(offset, field, mask):
    data = capture()
    t = 0
    for entry in data["runs"]:
        n = entry[0]
        if t <= offset < t+n:
            entry[field+1] ^= mask
            break
        t += n
    samples = b"".join(bytes((p, oe, out))*n for n, p, oe, out in data["runs"])
    data["sha256_pads_oe_out"] = sha256(samples).hexdigest()
    with pytest.raises((AssertionError, ValueError, KeyError)):
        decode(data)


@pytest.mark.parametrize("key", ("frame", "ack_gap", "both_enabled", "report", "ethernet_hex", "duplicate"))
def test_bad_annotation(key):
    data = capture()
    data["polls"][0][key] = "incorrect"
    with pytest.raises(AssertionError):
        decode(data)


def three():
    return json.loads(re.search(r"^const triple=(.*);$", HTML.read_text(), re.M)[1])


@pytest.mark.parametrize("lane", ("tx", "rx", "usb", "go"))
def test_changed_wire(lane):
    data = three()
    signal = data["signals"][lane]
    signal[len(signal) // 2][1] ^= 1
    with pytest.raises((AssertionError, ValueError, KeyError)):
        simultaneous(data)


@pytest.mark.parametrize("key", ("concurrent_drive_clocks", "host_accesses", "ACK"))
def test_bad_count(key):
    data = three()
    data["facts"][key] = not data["facts"][key]
    with pytest.raises(AssertionError):
        simultaneous(data)
