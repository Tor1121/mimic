# SPDX-License-Identifier: Apache-2.0
"""Read the package pins without a model, PIO assembler or controller driver."""
from argparse import ArgumentParser
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from examine import decode_packet, expected, intervals, network, usb_remainder  # noqa: E402


def require(ok, message):
    if not ok:
        raise ValueError(message)


def spi(name, ui, uo, *, quiet=12):
    """Read both directions on mode-0 rising SCK from the byte per clock."""
    require(quiet > 0 and set(ui) <= {0, 1, 2, 4, 6} and ui[:quiet] == bytes([1])*quiet and ui[-1] == 1,
            "Bad CSn, SCK or spare inputs")
    events = []
    ready = 0
    for region in re.finditer(b"[^\x01]+", ui):
        start, end = region.span()
        require(start >= ready, "Short CSn-high interval")
        bits = region.group()
        half = next((i for i in (3, 4) if len(bits) > i and bits[i] & 2), None)
        require(half is not None and len(bits) % (16*half) == 0, "Bad SPI clocks")
        ticks = 2*half
        rx = bytearray()
        tx = bytearray()
        for off in range(0, len(bits), 8*ticks):
            a, b = 0, 0
            for k in range(off, off+8*ticks, ticks):
                mos = bits[k] & 4
                require(bits[k:k+ticks] == bytes([mos])*half + bytes([mos|2])*half,
                        f"SPI edge or data at {start+k}")
                a = (a << 1) | (mos >> 2)
                b = (b << 1) | ((uo[start+k+half] >> 3) & 1)
            tx.append(a)
            rx.append(b)
        require(ticks == (6 if tx[0] >= 128 else 8), "SCK rate")
        require(len(tx) > 1 and (tx[0] >= 128 or not any(tx[1:])), "SPI command")
        if tx[0] == 0x8c:
            require(tx[1:] == bytes(4), "Unexpected filter or mode change")
        ready = end+2*ticks
        events.append([start, name, ticks, tx.hex(), rx.hex()])
    require(len(ui) >= ready, "Missing final deselect interval")
    require(events and events[0][3] == "0c00000000" and events[0][4][2:] == "00000000",
            "Missing filter read")
    return events


def packets_for(report):
    # Compare against the literal standard requests rather than the program's script.
    original = expected(False, report)
    groups = [[*original[:11]], original[11:26], original[26:32],
              original[35:44], original[44:53], original[53:59], original[60:]]
    result = groups[0] + groups[1]
    for numbers, items in zip(((11,), (12, 13, 14), (15,), (16,), (17,)), groups[2:], strict=True):
        result.extend(("host", "SOF", i) for i in numbers)
        result.extend(items)
    require(len(result) == 66, "Packet plan")
    return result


def resolve(pin, ho, he, do, de):
    require(set(he) <= {0, 12, 48, 60} and set(de) <= {0, 12}, "Unexpected enables")
    require(set(pin) == {0, 4, 8} and
            all(not (a & b) and p == ((x if a & 12 else y if b else 8) & 12)
                for p, x, a, y, b in zip(pin, ho, he, do, de, strict=True)),
            "Pair not resolved or contention")
    return sorted((a, b, who) for who, oe in (("host", he), ("device", de))
                  for a, b in intervals(oe, 12))


def inspect_lines(pin, ho, he, do, de, report=None):
    spans = resolve(pin, ho, he, do, de)
    start, end, owner = spans.pop(0)
    # Origin is the first service clock. Check against the last real SPI command too.
    zero = start - 2
    line = pin.translate(bytes(i >> 2 for i in range(256)))
    require(owner == "host" and line[start:end] == bytes([2, 2])+bytes(527999)+bytes([2])*4,
            "Wrong reset")
    packets = [decode_packet(line, who, a, b) for a, b, who in spans]
    control_only = report is None
    count = 62 if control_only else 66
    require(len(packets) == count, f"Got {len(packets)} packets")
    want = packets_for(report or "00"*8)[:count]
    gaps = {"ack": [], "response": [], "control": []}
    for i, (p, fields) in enumerate(zip(packets, want, strict=True)):
        require((p["source"], p["name"], p["value"]) == fields, f"Packet {i}: {p}")
        if i:
            gap = p["k"] - packets[i-1]["end"] + 4
            require(gap >= 8, "USB interpacket gap")
            if p["source"] == "device" or p["name"] == "ACK":
                require(gap <= 30, "USB turnaround")
                gaps["response" if p["source"] == "device" else "ack"].append(gap)
            elif p["name"] in ("IN", "OUT") and i < 62:
                gaps["control"].append(gap)
    sof = [p["k"]-zero for p in packets if p["name"] == "SOF"]
    require(sof == [(12+i)*48000+12 for i in range(17 if control_only else 18)], f"SOFs {sof}")
    setups = [i for i, p in enumerate(packets) if p["name"] == "SETUP"]
    post_reset = packets[setups[0]]["k"] - end + 4
    post_address = packets[setups[2]]["k"] - packets[setups[1]+5]["end"]
    require(post_reset >= 480000 and post_address >= 96000, "Recovery")
    result = dict(zero=zero, se0=[4, end-zero-4], packets=len(packets), sof=sof,
                  setup=[packets[i]["k"]-zero for i in setups], reset_recovery=post_reset,
                  address_recovery=post_address, gaps=gaps, status_end=packets[61]["end"]-zero)
    if control_only:
        require(not intervals(he, 48), "Transmit during enumeration")
        return result, packets
    (on, off), = intervals(he, 48)
    levels = ho.translate(bytes((i >> 4) & 3 for i in range(256)))
    frame = network(levels, on, off, bytes.fromhex(report))
    require(frame.startswith("0200000000020200000000010800") and
            packets[-1]["start"] <= on < packets[-1]["end"] <= off, "Ethernet frame")
    return dict(result, report_k=packets[-2]["k"]-zero, ack_end=packets[-1]["end"]-zero,
                ethernet=[on-zero, off-zero], frame=frame, overlap=packets[-1]["end"]-on), packets


def controllers(raw, commands, run):
    require(__debug__ and len(raw) == 9*run["clocks"], "Length or assertions disabled")
    h, d, pin, hu, ho, he, du, do, de = [raw[k::9] for k in range(9)]
    host, device = spi("h", h, hu), spi("d", d, du)
    require(len(host)+len(device) == len(commands) == run["accesses"] and
            sorted(host+device) == commands, "SPI readback or command")
    for entry, following in zip(commands, commands[1:]):
        start, _, rate, word, _ = entry
        require(start+(4*len(word)+2)*rate <= following[0], "Concurrent commands")
    require(host[-1][3] == "800f0f0000" and host[-1][0]+252 == run["host_idle"],
            "Unexpected host launch")
    require(set(h[run["host_idle"]:]) == {1} and set(d[run.get("queued", run.get("armed")):]) == {1},
            "Unexpected SPI during data")
    return host, device, (pin, ho, he, do, de)


def control_reads(service, packets):
    words = [bytes.fromhex(row[4][2:]) for row in service if row[3].startswith("37")]
    setup = [bytes.fromhex(packets[i+1]["value"]) for i, p in enumerate(packets) if p["name"]=="SETUP"]
    require(len(words) == 14 and all(words[i]+words[i+1] == req
                                    for i, req in zip((0, 4, 7, 11), setup, strict=True)),
            "SETUP bytes missing from MISO")


def counts(items):
    reads = [r for r in items if r[2] == 8]
    return dict(reads=len(reads), writes=len(items)-len(reads),
                read_data_bits=sum(4*len(r[3])-8 for r in reads))


def review(raw, commands, run):
    host, device, lines = controllers(raw, commands, run)
    report = run["report"]
    status, packets = inspect_lines(*lines, report)
    zero = status["zero"]
    require(zero == host[-1][0]+242, "Host launch phase")
    require(packets[-5]["end"] < run["chose"] < run["queued"] < packets[-4]["k"],
            "Report did not follow configuration")
    service = [row for row in device if row[0] >= run["host_idle"]]
    control_reads(service, packets)
    msg = bytes.fromhex(report)
    crc = usb_remainder([b >> i & 1 for b in msg for i in range(8)], 16, 0xa001)
    block = [(27, 1017)] + [(28, w) for w in [95, 0xc380, *struct.unpack("<4H", msg), crc]] + [(5, 32)]
    tail = [row for row in service if row[0] >= run["chose"]]
    require([r[3] for r in tail] == [struct.pack("<BI", k | 128, v).hex() for k, v in block]
            and tail[0][0] == run["chose"] and tail[-1][0]+252 == run["queued"],
            "Report publication")
    require(sha256(raw).hexdigest() == run["pins"], "Pins changed")
    return dict(status, clocks=len(lines[0]), report=report, host=counts(host), device=counts(device),
                service=counts(service), chose=run["chose"]-zero, queued=run["queued"]-zero,
                controller_slack=packets[-4]["k"]-run["queued"], pins=run["pins"])


def open_capture(folder):
    access = folder/"access.json"
    data = access.read_bytes() if access.is_file() else decompress((folder/"access.json.gz").read_bytes())
    return decompress((folder/"pins.gz").read_bytes()), json.loads(data), json.loads((folder/"run.json").read_bytes())


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(review(*open_capture(args.folder)), indent=2))
