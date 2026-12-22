# SPDX-License-Identifier: Apache-2.0
"""Reparse a saved single-turn capture with optional raw replay records."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from

from mimic import regs

from peers import CLOCK, COLUMNS, Options, Peers, reply_frame


def flattened(rows, duration):
    """One mid, pads, out, oe, peer entry per clock."""
    assert rows and rows[0][0] == 0
    data = bytearray()
    for row, after in zip(rows, rows[1:] + [[duration]]):
        assert len(row) == len(COLUMNS) and 0 <= row[0] < after[0] <= duration
        assert row[5] in (0, 1)
        data.extend(bytes(row[1:]) * (after[0]-row[0]))
    assert len(data) == duration*5
    return bytes(data)


def _from_tape(item, tape):
    data = bytearray()
    peer = [x for x in item["usb"] if x["driver"] == "peer"]
    for t in range(item["clocks"]):
        pos = 16*(item["setup"]+t)
        pads, mid = unpack_from("<HH", tape, pos)
        out, oe = unpack_from("<HB", tape, pos-6)
        external = any(p["start"] <= t < p["stop"] for p in peer)
        data.extend((mid, pads, out, oe, external))
    return data


def _tape(item, data, tape):
    assert sha256(tape).hexdigest() == item["replay_sha256"]
    n = len(tape)//16
    first = item["setup"]
    assert len(tape) == n*16 and n == item["replay_clocks"] == first+item["clocks"]+3
    assert sha256(tape[:first*16]).hexdigest() == item["setup_sha256"]
    for t in range(item["clocks"]):
        pos = 16*(first+t)
        pins, mid, flags = unpack_from("<HHB", tape, pos)
        out, oe = unpack_from("<HB", tape, pos-6)
        assert flags == 1 and data[5*t:5*t+4] == bytes([mid, pins, out, oe])
    for i, (reg, key) in enumerate(((regs.IRQ, "irq"), (regs.FLEVEL, "flevel"),
                                    (regs.PAGE_LOAD, "pending"))):
        assert unpack_from("<BBI", tape, (n-3+i)*16+4) == (12, reg, item[key])


def _waveform(item, data):
    reply, cfg = bytes.fromhex(item["reply"]), Options(fault=item["fault"] or "")
    service = None
    if "kernel" in item:
        kernel = item["kernel"]
        assert kernel["socket"] == item["request"] and kernel["answer"] == item["reply"]
        assert kernel["counters"] == dict(InDatagrams=1, OutDatagrams=1, InCsumErrors=1)
        assert reply_frame(reply, ident=kernel["ip_id"])[:-4].hex() == kernel["response"]
        service = lambda _: reply_frame(reply, fault=cfg.fault, ident=kernel["ip_id"])
    peer = Peers(bytes.fromhex(item["request"]), reply, cfg, service=service)
    for i in range(0, len(data), 5):
        mid, pins, out, oe, external = data[i:i+5]
        assert peer.step(out, oe) == (mid, pins)
        assert external == peer.trace[-1]
    result = peer.finish(item["irq"])
    assert all(item[k] == v for k, v in result.items())


def verify(path, tapes=None, *, controls=False):
    document = json.loads(path.read_text())
    assert document["format"] == 1 and document["clock_hz"] == CLOCK
    assert document["columns"] == COLUMNS and document["cases"]
    total, rejected = 0, 0
    for item in document["cases"]:
        if tapes or "rows" not in item:
            compressed = ((tapes or path.parent)/(item["replay_sha256"]+".gz")).read_bytes()
            if "gzip_sha256" in item:
                assert sha256(compressed).hexdigest() == item["gzip_sha256"]
            raw = gzip.decompress(compressed)
        else:
            raw = None
        data = flattened(item["rows"], item["clocks"]) if "rows" in item else _from_tape(item, raw)
        assert sha256(data).hexdigest() == item["pins_sha256"]
        _waveform(item, data)
        if raw is not None:
            _tape(item, data, raw)
        total += item["replay_clocks"]
        if controls and item["name"] in ("clean", "kernel"):
            # Recompute the digest to force the decoders themselves to reject.
            data_k = item["usb"][4]["k"]
            for t, column, bit in (
                (item["rx"]["start"]+1024, 0, 64),
                (item["usb"][1]["k"]+40, 1, 4),
                (item["tx"]["start"]+224, 2, 16),
                (data_k+24, 2, 4),
                (data_k+34, 3, 4),
                (item["usb"][-1]["k"]+20, 4, 1),
            ):
                changed = bytearray(data)
                changed[5*t+column] ^= bit
                try:
                    _waveform(dict(item, pins_sha256=sha256(changed).hexdigest()), changed)
                except AssertionError:
                    rejected += 1
                else:
                    raise AssertionError((t, column, bit))
    if len(document["cases"]) > 1:
        rows = {d["name"]: d for d in document["cases"]}
        assert len({d["setup_sha256"] for d in rows.values()}) == 1
        a, b, c = (rows[x] for x in ("clean", "new_report", "new_reply"))
        assert a["tx"]["bytes"] == c["tx"]["bytes"] != b["tx"]["bytes"]
        assert a["rx"]["bytes"] == b["rx"]["bytes"] != c["rx"]["bytes"]
        assert a["usb"][4]["bytes"] == b["usb"][4]["bytes"] != c["usb"][4]["bytes"]
        assert not rows["bad_crc"]["tx"] and len(rows["bad_udp"]["usb"]) == 3
        assert len(rows["lost_ack"]["usb"]) == 5 and not rows["lost_ack"]["completed"]
    if controls:
        assert rejected == 6
    return dict(cases=len(document["cases"]), clocks=total, rejected_controls=rejected)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("path", type=Path)
    ap.add_argument("--tapes", type=Path)
    ap.add_argument("--controls", action="store_true")
    args = ap.parse_args()
    print(verify(args.path, args.tapes, controls=args.controls))
