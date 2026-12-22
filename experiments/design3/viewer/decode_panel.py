# SPDX-License-Identifier: Apache-2.0
"""Decode the five polls and all 2,048 pixels per scan from pins."""
from base64 import b64decode
from binascii import crc32
from fractions import Fraction
from hashlib import sha256
from math import ceil
from pathlib import Path
from struct import iter_unpack
import sys
from zlib import decompress

from decode import intervals, network, octets, usb

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"panel"))
from panel_decode import decode, expected, read_tile, PERIOD  # noqa: E402


def signals(levels):
    """Take both Manchester samples again, now downstream of the damaged bit."""
    half = [levels[(12*j+10)//5] for j in range(1280)]
    assert all(a ^ b == 1 for a,b in zip(half[::2], half[1::2]))
    return octets([1-a for a in half[::2]])[8:]


def packets(source, link, events):
    enables = source[1::4]
    assert set(enables) == {0, 12, 48, 60}
    levels = bytes((p & ~oe) | (out & oe) for p,oe,out in zip(source[::4], enables, source[2::4]))
    line = bytes(x >> 2 & 3 for x in levels)
    tx = bytes(x >> 4 & 3 for x in levels)
    assert len(events) == 5 and set(link) == {0, 1}
    assert [e["kind"] for e in events] == ["fresh", "duplicate", "damaged", "silence", "fresh"]
    u, f = iter(intervals(enables,12)), iter(intervals(enables,48))
    source_line = bytes(a & 1 for a in tx)
    delta = [i for i,(a,b) in enumerate(zip(source_line,link,strict=True)) if a != b]
    assert 4 <= len(delta) <= 5 and delta == list(range(delta[0],delta[-1]+1))
    toggle, prev, t, decoded = "DATA0", None, 0, []
    for i,event in enumerate(events):
        quiet = event["kind"] == "silence"
        group = []
        for _ in range(2 if quiet else 4):
            packet = usb(line, t, len(line))
            assert all(x == 2 for x in line[t:packet["first"]])
            t = packet["end"]
            group.append(packet)
        sof, token = group[:2]
        assert sof["kind"] == "sof" and token["kind"] == "in"
        for p,key in zip((sof,token),("sof","token")):
            assert next(u) == [p["first"]-2,p["end"]]
            assert p["first"] == event[key]+2
        assert int.from_bytes(bytes.fromhex(sof["hex"])[2:],"little") & 2047 == event["frame"] == (2046+i)%2048
        assert int.from_bytes(bytes.fromhex(token["hex"])[2:],"little") & 2047 == 11+(1<<7)
        assert event["token"] == events[0]["token"] + 48000*i
        info = dict(usb=group)
        decoded.append(info)
        if quiet:
            assert event["pid"] == toggle
            assert all(event[key] is None for key in ("ack","release","report","start","end"))
            continue
        data, ack = group[2:]
        assert data["kind"] == event["pid"] and ack["kind"] == "ack"
        assert next(u) == [ack["first"]-1, ack["end"]]
        assert (ack["first"],ack["end"]) == (event["ack"],event["release"])
        report = bytes.fromhex(data["hex"])[2:-2]
        assert report.hex() == event["report"]
        if event["kind"] == "duplicate":
            assert data["kind"] != toggle and prev == report
            assert event["start"] is None and event["end"] is None
            continue
        assert data["kind"] == toggle
        toggle = "DATA1" if toggle == "DATA0" else "DATA0"
        prev = report
        start, end = next(f)
        assert (start,end) == (event["start"],event["end"])
        assert ack["first"] < start < ack["end"] < end and ack["end"]-start == 65
        sent = bytes.fromhex(network(tx,start,end,report))
        got = signals(link[start:end])
        fcs = int.from_bytes(got[-4:], "little")
        computed = crc32(got[:-4])
        if event["kind"] == "damaged":
            # Bit 3 of frame byte 56 lies after eight preamble bytes.
            # Compare *all* line samples, including edges which the
            # Manchester half-bit decoder itself never looks at.
            bit = (8+56)*8 + 3
            bounds = [start+ceil(Fraction(24,5)*j + Fraction(1,2)) for j in (bit, bit+1)]
            assert delta == list(range(*bounds)) and bounds[1] < end
            assert [a^b for a,b in zip(sent,got,strict=True)] == [0]*56 + [8] + [0]*15
            assert fcs != computed
            info["damage"] = [delta[0], delta[-1]+1]
        else:
            assert got == sent and fcs == computed
        info.update(sent=sent.hex(), received=got.hex(), fcs=f"{fcs:08x}", computed=f"{computed:08x}")
    assert next(u, None) is None and next(f,None) is None and all(x == 2 for x in line[t:])
    return decoded


def display(capture):
    summary = capture["summary"]
    clocks = summary["clocks"]
    assert clocks == 30*PERIOD
    raw = {}
    for key, stride, digest in (("source",4,"source_sha256"),("wire",1,"link_sha256"),("panel",3,"sha256")):
        data = decompress(b64decode(capture["raw"][key], validate=True))
        assert len(data) == stride*clocks and sha256(data).hexdigest() == summary[digest]
        raw[key] = data
    events = summary["events"]
    decoded = packets(raw["source"],raw["wire"],events)
    readings = list(iter_unpack("<HB",raw["panel"]))
    result = decode(readings)
    masks, states, images = {}, [], []
    want, swaps = bytes(8), []
    good = [row for row,p in zip(events,decoded) if p.get("fcs") and p["computed"] == p["fcs"]]
    assert len(good) == 2
    for i,line in enumerate(result["scans"]):
        if good and good[0]["end"] < i*PERIOD:
            want = bytes.fromhex(good.pop(0)["report"])
        pixels = line.pop("pixels")
        report = read_tile(pixels)
        assert report == want and pixels == expected(want), f"wrong image at scan {i}"
        line["read"] = report.hex()
        if pixels not in masks:
            masks[pixels] = len(images)
            images.append("".join(str(c) for c in pixels))
            swaps.append([i,report.hex()])
        states.append(masks[pixels])
    assert not good and swaps == summary["swaps"]
    assert result["columns"] == 30720 and (result["setup"],result["hold"]) == (3,3)
    assert all(summary[k] == v for k,v in result.items())
    rises = [i for i,(value,_) in enumerate(readings)
             if value & 256 and not readings[i-1][0] & 256]
    ticks = [r-result["scans"][0]["latched"][0][0] for r in rises[:64]]
    assert [t+dt for scan in result["scans"] for t,_ in scan["latched"] for dt in ticks] == rises
    return dict(tiles=images, index=states, transfers=decoded, columnOffsets=ticks)
