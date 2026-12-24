# SPDX-License-Identifier: Apache-2.0
"""Decode the pins independently of the peripheral driver and both RTL cores."""
from argparse import ArgumentParser
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

from commands import HERE, LATE, START, END, inputs, require
from run import CASES
sys.path.insert(0, str(HERE.parent))
from damage import encode  # noqa: E402
from examine import boundary, decode_packet, inspect, intervals, usb_remainder  # noqa: E402


def command_check(htail, dtail, mode, delay, message):
    require(len(htail) == len(dtail) == (END-START)*16, "Short continuation")
    # The sender has no register traffic at all. Check address and data even
    # on disabled bus clocks, as well as the absence of any mid-cycle inputs.
    for tape in (htail, dtail):
        for offset in (1, 2, 3, 13, 14, 15):
            require(not any(tape[offset::16]), "Unexpected edge or padding")
    require(all(not any(htail[k::16]) for k in range(4, 10)), "Access on USB host")
    expected = bytearray(len(dtail))
    if mode != "empty":
        bits = [value >> k & 1 for value in message for k in range(8)]
        crc = usb_remainder(bits, 16, 0xa001) ^ (mode == "crc")
        writes = {0: (27, 1017), 30: (5, 32)}
        for index, value in enumerate([95, 0xc380, *struct.unpack("<4H", message), crc]):
            writes[4*(index+1)] = 28, value
        for n, (address, value) in writes.items():
            struct.pack_into("<BBI", expected, 16*(delay+n)+4, 2, address, value)
    require(all(expected[k::16] == dtail[k::16] for k in range(4, 10)),
            "Wrong operation on peripheral bus")


def silence(host, device, mode, message):
    # Only responses to the last IN can differ. The earlier connection and
    # control transfers were checked once, and their complete digests match.
    _, pin, ho, he = boundary(host, END, True)
    _, other, do, de = boundary(device, END, False)
    require(other == pin and set(pin) == {0, 4, 8}, "Different USB levels")
    for p, x, y, a, b in zip(*(v[START:] for v in (pin, ho, do, he, de)), strict=True):
        require(not (a & b) and p == ((x if a & 12 else y if b else 8) & 12),
                "Unconnected or contended USB")
    require(not any(v & 48 for v in he), "Unexpected Ethernet drive")
    line = pin.translate(bytes(i >> 2 for i in range(256)))
    spans = sorted((i+START, j+START, side)
                   for side, signals in (("host", he), ("device", de))
                   for i, j in intervals(signals[START:], 12))
    require([s for _, _, s in spans] == ["host", "host", "device"], "Unexpected ACK or token")
    sof, poll = (decode_packet(line, side, a, b) for a, b, side in spans[:2])
    require((sof["name"], sof["value"], sof["k"]) == ("SOF", 14, 1248012) and
            (poll["name"], poll["value"]) == ("IN", 139), "Different final poll")
    a, b, _ = spans[2]
    start = line.index(1, a, b)
    require(line[a:start] == bytes([2])*(start-a) and 8 <= start-poll["end"]+4 <= 30,
            "Unexpected device timing")
    response = encode(0xc3, message, damage_crc=True) if mode == "crc" else encode(0x5a)
    require(line[start:b] == response, "Different response to last poll")
    return dict(response="bad CRC" if mode == "crc" else "NAK", usb_start=start, usb_end=b,
                ack=False, ethernet=None, overlap=0)


def check_case(start, tails, mode, delay, report, label):
    message = bytes.fromhex(report)
    command_check(*tails, mode, delay, message)
    host, device = (a + b for a, b in zip(start, tails, strict=True))
    result = dict(report=report if mode != "empty" else None,
                  publish=START+delay+30 if mode != "empty" else None,
                  peripheral_writes=9 if mode != "empty" else 0,
                  host_tail=sha256(tails[0]).hexdigest(), device_tail=sha256(tails[1]).hexdigest())
    if mode != "ok" or label == "missed":
        result.update(silence(host, device, mode, message))
        if label == "missed":
            require(result["publish"] > result["usb_end"], "Report was on time")
    else:
        r, packets = inspect(host, device, report=report)
        require(r["packet_count"] == 63 and r["overlap"] == 62, "Different transfer timing")
        require(packets[-2]["value"] == report and r["host"]["reads"] == r["host"]["writes"] == 0,
                "Host involvement or changed report")
        if label in ("ones", "mixed"):
            original = LATE if label == "ones" else LATE.parent/"live"
            archived = json.loads((original/"receipt.json").read_bytes())
            require(r["host"] == archived["host"] and r["frame"] == archived["frame"],
                    "Changed original host capture")
        result.update(response="DATA0", usb_start=packets[-2]["k"], usb_end=packets[-2]["end"],
                      ack=True, ack_end=r["ack_end"], ethernet=r["ethernet"],
                      frame=r["frame"], overlap=r["overlap"])
    return result


def review(folder):
    require(__debug__, "Use an interpreter with assertions enabled")
    meta = json.loads((folder/"run.json").read_bytes())
    data, digests = inputs()
    require((folder/"commands.bin").read_bytes() == data and meta["commands"] == sha256(data).hexdigest()
            and meta["expected_start"] == digests and len(data) == meta["bytes"], "Changed program")
    start = [(folder/f"start.{who}").read_bytes() for who in ("host", "device")]
    require([sha256(d).hexdigest() for d in start] == [digests[k] for k in ("host", "device")],
            "Different startup trace")
    cases = meta["cases"]
    if list(cases) == ["fresh"]:
        mode, delay, payload = cases["fresh"]
        require(mode == "ok" and delay == 0 and len(bytes.fromhex(payload)) == 8,
                "Unexpected new report")
    else:
        require(cases == {name: list(row) for name, row in CASES.items()}, "Different trial list")
    result = dict(tree="7b1f0c7a9351f63507c05f35999b32d04a915a90", clock=48000000, stop=END,
                  choice=START, commands=meta["commands"], start=digests, trials={})
    for name, fields in cases.items():
        tails = [decompress((folder/f"{name}.{who}.gz").read_bytes()) for who in ("host", "device")]
        result["trials"][name] = check_case(start, tails, *fields, name)
    return result


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    print(json.dumps(review(p.parse_args().folder), indent=2))
