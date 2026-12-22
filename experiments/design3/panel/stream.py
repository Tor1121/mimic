# SPDX-License-Identifier: Apache-2.0
"""Continuously sample a panel driven by the 48 MHz SOF reporting program."""
import argparse
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
from zlib import compress

from bench import Probe
from direct import DP, configurator
from display import damage, scan
from matrix import install
from mimic.sim import Sim
from panel_decode import decode, expected, PERIOD, read_tile
from repeat import arm

# Bitmap data supplied by the peripheral, one byte per row. The tuples
# below are chosen after both sets of host transactions end.
FIRST = "3c4281a58199423c"
DISCARDED = "ff818181818181ff"
LAST = "66ffffffff7e3c18"


def pixels(pins):
    return b"".join(pack("<HB", level, enable) for level,enable in pins)


def run(choose, *, capture=None):
    tx, rx = Sim(), Sim()
    tx.pads_in = 1 << DP
    gt, gr = configurator(tx), configurator(rx)
    arm(tx.host, cadence="sof", first_frame=2046, ack_retry=True, early_grant=True)
    install(rx.host, stream=True)
    setup = [gt(True), gr(True)]
    first, damaged, last = map(bytes, choose())
    if any(len(data) != 8 for data in (first, damaged, last)):
        raise ValueError("give three eight-byte tiles")
    if len({bytes(8), first, damaged, last}) != 4:
        raise ValueError("use different nonempty images to test the transition")
    reports = [(first, "DATA0", "fresh"), (first, "DATA0", "duplicate"),
               (damaged, "DATA1", "damaged"), (last, "DATA0", "silence"),
               (last, "DATA0", "fresh")]
    stream, source = bytearray(), bytearray()
    events = []
    for i,(data,pid,kind) in enumerate(reports):
        base = len(stream)
        number = (2046+i) % 2048
        quiet = kind == "silence"
        p = Probe(data, pid=pid, repeat=True, frame_number=number, fault="silence" if quiet else None)
        levels = bytearray()
        for _ in range(48000 + 8192*(i == 0)):
            oe, out = tx.model.pads_oe, tx.model.pads_out
            pads = p.sample(oe, out) & ~1
            levels.append((oe & out) >> 4 & 1)
            source.extend(pack("<BBH", pads, oe, out))
            tx.model.step(pads)
        p.check(None if quiet else data, duplicate=kind == "duplicate")
        if kind == "damaged":
            levels = damage(levels, p.ether_start, True)
        stream.extend(levels)

        def at(value):
            return None if value is None else value+base

        events.append(dict(frame=number, pid=pid, kind=kind, report=None if quiet else data.hex(),
                           sof=at(p.sof_start), token=at(p.token_start), ack=at(p.ack_start),
                           release=at(p.usb_end), start=at(p.ether_start), end=at(p.ether_end)))
    assert all(b["token"]-a["token"] == 48000 for a,b in zip(events, events[1:]))
    for evt in events:
        if evt["start"] is not None:
            assert evt["ack"] < evt["start"] < evt["release"] < evt["end"]
    scans = (len(stream)+PERIOD-1)//PERIOD+1
    for _ in range(scans*PERIOD-len(stream)):
        assert not tx.model.pads_oe
        source.extend(pack("<BBH", 1 << DP, tx.model.pads_oe, tx.model.pads_out))
        stream.append(0)
        tx.model.step(1 << DP)
    pins = scan(rx, stream, scans)
    result = decode(pins)
    swaps, previous = [], None
    for i,row in enumerate(result["scans"]):
        sample = row.pop("pixels")
        tile = read_tile(sample)
        assert sample == expected(tile), ("partial image", i, tile.hex())
        row["read"] = tile.hex()
        if tile != previous:
            swaps.append([i, tile.hex()])
        previous = tile
    assert [data for _,data in swaps] == [bytes(8).hex(), first.hex(), last.hex()], swaps
    for (i,_),evt in zip(swaps[1:], (events[0],events[-1]), strict=True):
        assert 0 < i*PERIOD - evt["end"] < PERIOD
    result.update(swaps=swaps, events=events, clocks=len(stream), setup_sha256=setup,
                  source_sha256=sha256(source).hexdigest(), link_sha256=sha256(stream).hexdigest())
    if capture:
        # Capture every clock. Repeated sync patterns compress particularly well.
        records = dict(source=source, wire=stream, panel=pixels(pins))
        assert sha256(records["panel"]).hexdigest() == result["sha256"]
        raw = {k:b64encode(compress(v, 9)).decode("ascii") for k,v in records.items()}
        with Path(capture).open("x") as f:
            json.dump(dict(raw=raw, summary=result),f,separators=(",",":"))
            print(file=f)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture", type=Path)
    p.add_argument("--live", action="store_true")
    args = p.parse_args()

    def choose():
        if args.live:
            print("Both chips armed. Give each bitmap as 16 hex digits, one byte per row.")
            return [bytes.fromhex(input(name + " > ")) for name in ("First", "To damage", "Last")]
        return list(map(bytes.fromhex, (FIRST, DISCARDED, LAST)))

    print(json.dumps({k:v for k,v in run(choose, capture=args.capture).items() if k != "scans"}, indent=2))
