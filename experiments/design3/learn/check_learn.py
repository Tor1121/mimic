# SPDX-License-Identifier: Apache-2.0
"""Check the reader without any assembler, proof engine or RTL simulator."""
from base64 import b64decode, b64encode
from hashlib import sha256
import json
from zlib import compress

import pytest

from phases import arming, corruptions, make, summary
from read import HERE, group, inspect, raw_tape, unpack
from package import spi_words, stimulus

ROOT = HERE / "evidence"


def record(mode="fair"):
    return json.loads((ROOT / f"{mode}.json").read_bytes())


def revised(r, c, byte, xor):
    # Re-sign each corrupt trace to make sure the semantic checks do the work.
    raw = bytearray(raw_tape(r))
    raw[c*16+byte] ^= xor
    return dict(r, sha256=sha256(raw).hexdigest(), tape=b64encode(compress(raw)).decode())


def test_three_modes():
    found = group(ROOT)
    assert [x["ready"] for x in found["fair"]] == [[696, 795], [2478, 2577]]
    assert [x["ready"] for x in found["alone"]] == [[535, 634], [2410, 2509]]
    assert found["priority"][0]["ready"] == []
    for mode, sessions in found.items():
        assert sessions[0]["table"] == "4fb3128de60a95c"
        assert sessions[0]["examples"] == 15 and sessions[0]["queries"] == 901
        if mode != "priority":
            assert sessions[1]["table"] == "4f13108de60395c"
            assert sessions[1]["examples"] == 6 and sessions[1]["queries"] == 901
            assert sum(s["answers"] for s in sessions) == 1802


@pytest.mark.parametrize("mode", ["fair", "alone", "priority"])
def test_one_upload(mode):
    r = record(mode)
    rows = unpack(r)[:r["setup"]]
    spans = [(a, v) for _, _, f, a, v, *_ in rows if f]
    good = stimulus(rows)
    bad = stimulus(rows, True)
    assert spi_words(good) == spans
    assert [(a, b) for a, b in zip(spans, spi_words(bad), strict=True) if a != b] == [
        ((28, 0xa0a0), (28, 0xa0a1))]
    changes = [i for i,(x,y) in enumerate(zip(good,bad,strict=True)) if x != y]
    assert changes == list(range(changes[0], changes[0]+6))
    with pytest.raises(AssertionError):
        spi_words(good[:-20])


@pytest.mark.parametrize("position,byte,bit,reason", [
    (0,6,1,"arbiter"),
    (3,6,1,"prefilled code"),
    (135,6,1,"different upload"),
    (484,6,1,"start"),
    (485,4,2,"host active"),
    (485,11,4,"background"),
    (485+71,0,4,"lesson timing"),
    (485+430,1,64,"lesson timing"),
    (485+431,1,64,"commit"),
    (485+696,11,1,"ready order|wrong start"),
    (485+697,11,16,"data while reloading"),
    (485+698,11,16,"reply"),
    (485+840,0,1,"illegal query|missing query"),
    (485+843,11,16,"reply"),
    (485+846,12,1,"wiring"),
    (485+860,3,8,"wiring"),
    (485+865,11,8,"spare output"),
    (485+870,14,128,"wiring"),
    (485+1740,0,2,"reply at 1743"),
    (485+1745,11,32,"reply"),
    (485+1749,11,64,"reply"),
    (485+1750,11,3,"return handshake"),
    (485+2082,11,4,"background slot"),
    (485+2481,11,64,"reply"),
    (485+3050,11,128,"reply"),
    (485+3622,11,32,"readback pins"),
    (485+3622+413,6,1,"SRAM readback"),
    (485+3622+478,6,1,"instruction"),
    (485+3622+488,6,1,"instruction"),
    (485+3622+574,6,1,"instruction"),
    (4775,6,1,"instruction"),
])
def test_changed_clock(position, byte, bit, reason):
    with pytest.raises(ValueError,match=reason):
        inspect(revised(record(),position,byte,bit), "fair")


def test_exhaustive_meaning():
    # The first F,1 in the second half is unique on the odd phase.
    r = record()
    bad = revised(r, 485+840+871, 0, 28)
    with pytest.raises(ValueError, match="adjacent pair at parity 1"):
        inspect(bad, "fair")


@pytest.mark.parametrize("how", ["trailing", "hash", "size", "memory", "fetched"])
def test_altered_record(how):
    r = record()
    if how == "trailing":
        r["tape"] = b64encode(b64decode(r["tape"]) + b"!").decode()
    elif how == "hash":
        r["sha256"] = "0" * 64
    elif how == "size":
        r["clocks"] -= 1
    elif how == "memory":
        r["memory"][30] ^= 1
    else:
        r["fetched"][1][0] ^= 1
    with pytest.raises(ValueError):
        inspect(r, "fair")


def test_phase_record():
    boot = arming()
    rows = []
    for i in range(198):
        raw, row, first = make(boot, i)
        rows.append(row)
        (query, a), (reply, b) = corruptions(boot,raw,first,row)
        assert a == first+3
        assert b == row["ready"][0]+len(boot)//16+2
        assert query[:16*first] == raw[:16*first] and query[16*first+1:] == raw[16*first+1:]
        assert query[16*first] != raw[16*first]
        diff = [n for n,(x,y) in enumerate(zip(raw,reply,strict=True)) if x != y]
        assert diff == list(range(diff[0], diff[0]+24*16, 16))
    assert summary(boot, rows) == record("phases")
