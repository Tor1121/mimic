# SPDX-License-Identifier: Apache-2.0
"""Read the GPIO, USB and SPI levels. No hardware model or stimulus generator."""
from argparse import ArgumentParser
from gzip import decompress
import json
from pathlib import Path
import sys

from read_pair import (HERE, control_reads, controllers, counts, inspect_lines,
                       intervals, network, open_capture, require, resolve)
from service import verify

sys.path.insert(0, str(HERE.parents[1]/"bridge"))
from audit_bridge import digest, packet, receive  # noqa: E402


def preload(device, deadline):
    uploads = [r for r in device if r[3][:2] in ("9b", "9c")]
    require(len(uploads) == 64 and uploads[-1][0]+129*48+12 < deadline, "Page upload timing")
    image = bytearray()
    for page, (addr, data) in enumerate(zip(uploads[::2], uploads[1::2], strict=True)):
        require(addr[3] == "9b"+(32*page).to_bytes(4, "little").hex(), "Page pointer")
        words = bytes.fromhex(data[3])
        require(words[0] == 0x9c and len(words) == 129, "Page size")
        for i in range(1, len(words), 4):
            require(words[i+2:i+4] == bytes(2), "High bits in halfword")
            image.extend(words[i:i+2])
    expected = json.loads((HERE.parents[1]/"bridge/c2.json").read_bytes())["pages_sha256"]
    require(digest(image) == expected, "Page bytes")
    return expected


def check_change(raw, device, switch, armed):
    rows = [r for r in device if r[0] >= switch]
    lead = rows[0][0]-switch
    require(0 <= lead < 6 and armed-rows[0][0] == 31680 and rows[-1][0]+252+24 == armed,
            "Change length")
    reads = [(int(r[3][:2], 16), int.from_bytes(bytes.fromhex(r[4][2:]), "little"))
             for r in rows if r[2] == 8]
    require(reads == [(1, 0x0f000f00), (0x43, 22), (0, 0), (0x69, 2)], "Change MISO")
    bursts = [(len(r[3])-2)//4 for r in rows if r[3].startswith("90")]
    require(len(rows) == 82 and bursts == [25, 32, 32, 30] and rows[-1][3] == "800f000000",
            "Change commands")
    # Compare every SCK, select, MOSI and read sample with the earlier
    # switch-only capture. Normalize only the initial phase wait to one.
    start = rows[0][0]
    ui = raw[9*start+1:9*armed:9]
    serial = bytearray([2])
    serial.extend((v & 4) | (v & 1) << 1 | (v & 2) >> 1 for v in ui)
    for a, _, ticks, _, _ in rows:
        if ticks == 8:
            for clock in range(a+68, a+320, 8):
                serial[1+clock-start] |= 8 | (raw[clock*9+6] & 8) << 1
    earlier = json.loads((HERE.parents[1]/"bridge/e1-spi.json").read_bytes())["comparison"]["serial"]
    require(digest(serial) == earlier["pin_sha256"], "Different change sequence")
    return dict(transactions=len(rows), lead=lead, length=armed-switch, reads=[list(r) for r in reads],
                instruction_bursts=bursts, words=len(rows)-len(reads)-len(bursts)+sum(bursts),
                normalized_sha256=digest(serial))


def polls(lines, seen, arm, lost):
    pin, ho, he, do, de = lines
    first = 29*48000 + 12
    require(len(pin) == first + 6*48000 + 6600 - arm and len(seen) == 2*len(pin), "Receiver duration")
    require(arm < first-200 and type(lost) is bool, "Arrival or fault")
    spans = resolve(*lines)
    mid, rd = seen[::2], seen[1::2]
    inputs = receive(rd, mid, arm, [first-200, first+2*48000-200, first+5*48000-12000])
    reports = [r["carried"] for r in inputs[1:]]
    require(reports[0] != reports[1], "Indistinguishable reports")
    line = pin.translate(bytes(i >> 2 for i in range(256)))
    levels = ho.translate(bytes(i >> 4 & 3 for i in range(256)))
    bursts = intervals(he, 48)
    expected = bytearray(pin)
    rows, outgoing, missing = [], [], None
    previous = 0
    for i, offer in enumerate([None, None, None, 0, 0 if lost else None, 1, None]):
        sof = packet(line, spans, "host", "sof")
        token = packet(line, spans, "host", "in")
        require(sof["k"]+arm == first+i*48000 and sof["value"] == 17+i, "SOF")
        require(token["k"]-sof["k"] == 323 and token["value"] == 139, "Endpoint")
        require(sof["start"] >= previous and token["start"] >= sof["end"], "Poll spacing")
        kind = "nak" if offer is None else f"DATA{offer}"
        reply = packet(line, spans, "device", kind)
        gap = reply["k"]-token["end"]+4
        require(gap == (18 if offer is None else 20), f"Response gap {gap}")
        row = dict(frame=sof["value"], sof=arm+sof["k"], token=arm+token["k"], kind=kind,
                   reply=arm+reply["k"], gap=gap)
        previous = reply["end"]
        if offer is not None:
            fresh = i != 4
            require(reply["value"] == reports[offer], "Unexpected report bytes")
            ack = packet(line, spans, "host", "ack")
            ack_gap = ack["k"]-reply["end"]+4
            require(ack_gap == (19 if fresh else 18), f"ACK gap {ack_gap}")
            previous = ack["end"]
            row.update(report=reply["value"], ack=[arm+ack["start"], arm+ack["end"]],
                       ack_gap=ack_gap, fresh=fresh)
            if lost and i == 3:
                missing = row["ack"]
                expected[ack["start"]:ack["end"]] = bytes([8])*(ack["end"]-ack["start"])
            if fresh:
                on, off = bursts.pop(0)
                overlap = ack["end"]-on
                require(ack["k"] < on < ack["end"] < off and 62 <= overlap <= 65, "ACK overlap")
                frame = network(levels, on, off, bytes.fromhex(reply["value"]))
                require(frame.startswith("0200000000020200000000010800"), "Ethernet header")
                outgoing.append(frame)
                previous = off
                row.update(tx=[on+arm, off+arm], overlap=overlap)
        rows.append(row)
    require(not spans and not bursts and len(outgoing) == 2, "Extra or missing transmissions")
    mask = bytes(i & ~64 for i in range(256))
    require(mid.translate(mask) == rd.translate(mask) == expected, "Receiver USB or fault window")
    return dict(inputs=inputs, reports=reports, polls=rows, masked=missing, forwarded=outgoing,
                spare=first-200-arm, packets=62+21+2+int(lost))


def audit(raw, commands, run, inputs):
    host, device, lines = controllers(raw, commands, run)
    active, arm = run["switch"], run["armed"]
    status, packets = inspect_lines(*(line[:arm] for line in lines))
    zero = status["zero"]
    require(zero == host[-1][0]+242 and packets[-1]["end"] < active < arm, "Switch timing")
    service = [r for r in device if run["host_idle"] <= r[0] < active]
    control_reads(service, packets)
    control = verify(packets, service, zero)
    image = preload(device, host[0][0])
    change = check_change(raw, device, active, arm)
    capture = polls(tuple(line[arm:] for line in lines), inputs, arm-zero, run["lost_ack"])
    require(capture["reports"] == run["reports"], "Network data did not arrive")
    require(digest(inputs.translate(bytes(i & 64 for i in range(256)))) == run["gpio6"] and
            digest(inputs) == run["inputs"] and digest(raw) == run["pins"], "Recording digest")
    return dict(clocks=len(lines[0]), pins=run["pins"], receiver=run["inputs"],
                host=counts(host), device=counts(device), pages_sha256=image,
                startup=status, service=counts(service), control=control, switch=active-zero,
                change=change, armed=arm-zero, **capture)


def read(folder):
    return audit(*open_capture(folder), decompress((folder/"inputs.gz").read_bytes()))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    print(json.dumps(read(p.parse_args().folder), indent=2))
