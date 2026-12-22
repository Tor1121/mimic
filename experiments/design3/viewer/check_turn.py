# SPDX-License-Identifier: Apache-2.0
"""Independent tests of the round-trip decoder, including re-signed damaged captures."""
from base64 import b64decode, b64encode
from binascii import crc32
from hashlib import sha256
import json
from pathlib import Path
import zlib

import pytest

from decode_turn import check_all, datagram, read, rx_frame, tape, trace, tx_frame

FILE = Path(__file__).with_name("roundtrip.json")


def test_all():
    cases = read(FILE)
    assert sum(c["replay_clocks"] for c in cases) == 74346
    assert [c["completed"] for c in cases] == [True, True, True, False, False, False]
    assert [c["overlap"] for c in cases[:3]] == [[[578, 656]], [[575, 652]], [[578, 656]]]


def clean():
    return json.loads(FILE.read_bytes())[0]


@pytest.mark.parametrize("key", ["setup_sha256", "replay_sha256", "rtl_matches", "reply", "request", "name"])
def test_bad_control(key):
    cases = json.loads(FILE.read_bytes())
    cases[1][key] = cases[0][key] if key in ("request", "name", "replay_sha256") else "different"
    with pytest.raises(ValueError):
        check_all(cases)


@pytest.mark.parametrize("field", ["irq", "completed", "pending", "pins_sha256", "overlap", "request", "reply",
                                   "replay_clocks", "fault"])
def test_changed_claim(field):
    case = clean()
    case[field] = False if field == "completed" else "different"
    with pytest.raises(ValueError):
        trace(case)


@pytest.mark.parametrize("clock,offset,mask,error", [
    (7000, 4, 2, "Host access"), (3, 0, 1, "Conflicting levels"),
    (615, 12, 4, "Unpaired output"), (3189, 10, 16, "Conflicting levels"),
    (10241, 6, 1, "Unmatched readback"),
])
def test_changed_record_with_updated_digest(clock, offset, mask, error):
    case = clean()
    raw = bytearray(zlib.decompress(b64decode(case["tape"])))
    raw[16*(case["setup"]+clock)+offset] ^= mask
    case["replay_sha256"] = sha256(raw).hexdigest()
    case["tape"] = b64encode(zlib.compress(raw)).decode()
    with pytest.raises(ValueError, match=error):
        trace(case)


@pytest.mark.parametrize("direction", ["tx", "rx"])
def test_manchester_edge(direction):
    case = clean()
    raw = tape(case)
    low = case[direction]["start"]
    if direction == "rx":
        raw[4*(low+179)] ^= 64
        with pytest.raises(ValueError, match="RX"):
            rx_frame(raw)
    else:
        levels = bytearray(x >> 4 & 3 for x in raw[1::4][low:case["tx"]["stop"]])
        levels[1047] ^= 3
        with pytest.raises(ValueError):
            tx_frame(levels)


@pytest.mark.parametrize("offset", [5, 16, 20, 24, 35, 40, 47, 52])
def test_legitimate_fcs_wrong_payload(offset):
    body = bytearray.fromhex(clean()["rx"]["bytes"])[:-4]
    body[offset] ^= 2
    with pytest.raises(ValueError):
        datagram(body+crc32(body).to_bytes(4, "little"), True)
