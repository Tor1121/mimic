# SPDX-License-Identifier: Apache-2.0
"""A changed assertion, colour, timestamp or packet must fail independently."""
from base64 import b64decode, b64encode
from hashlib import sha256
import json
from pathlib import Path
import zlib

import pytest

from decode_panel import display, PERIOD


def capture():
    return json.loads((Path(__file__).resolve().parents[1]/"panel/pins.json").read_bytes())


def test_five_polls():
    data = display(capture())
    assert data["index"] == [0]*6 + [1]*22 + [2]*2
    assert data["transfers"][2]["damage"] == [147038,147043]
    assert len(data["columnOffsets"]) == 64


@pytest.mark.parametrize("key,field", [("damaged", "kind"), ("duplicate", "report"), ("silence", "ack"),
                                        ("fresh", "token"), ("damaged", "frame")])
def test_wrong_poll(key,field):
    example = capture()
    event = next(x for x in example["summary"]["events"] if x["kind"] == key)
    event[field] = 33
    with pytest.raises((ValueError, AssertionError)):
        display(example)


@pytest.mark.parametrize("key,stride,t,byte,mask", [
    ("source",4,47664,1,12), ("source",4,48002,2,12), ("source",4,48570,2,48),
    ("wire",1,147038,0,1), ("wire",1,243641,0,1),
    ("panel",3,540,1,2), ("panel",3,545,1,4), ("panel",3,540,1,16),
    ("panel",3,PERIOD*29+146,0,8), ("panel",3,PERIOD*6+10,2,1),
    ("panel",3,PERIOD*27+15,1,1),
])
def test_changed_wire(key, stride, t, byte, mask):
    example = capture()
    raw = bytearray(zlib.decompress(b64decode(example["raw"][key])))
    raw[t*stride+byte] ^= mask
    example["raw"][key] = b64encode(zlib.compress(raw)).decode()
    digest = {"panel":"sha256","source":"source_sha256","wire":"link_sha256"}[key]
    example["summary"][digest] = sha256(raw).hexdigest()
    with pytest.raises((ValueError, AssertionError, KeyError)):
        display(example)


def test_wrong_pixel_digest():
    example = capture()
    example["summary"]["scans"][7]["sha256"] = example["summary"]["scans"][0]["sha256"]
    with pytest.raises(AssertionError):
        display(example)
