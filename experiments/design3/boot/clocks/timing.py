# SPDX-License-Identifier: Apache-2.0
"""Recover physical intervals from each sender's local clock. No chip or driver."""
from argparse import ArgumentParser
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"pins"))
from read_pair import (control_reads, decode_packet, intervals, network, packets_for,
                       require, spi)  # noqa: E402
from service import verify  # noqa: E402
from read_bridge import preload, receive  # noqa: E402
from decode import usb  # noqa: E402

U = 1_000_000
BASE = HERE.parent/"pins/evidence/lost"
# The three original zero-flight recordings use clocks.cpp at 49951cc.
FIRST_DRIVER = "d985287b037d8772d541915f44ad354a2b531c13a5ed7825f1b11d97383f59f7"


class Side:
    def __init__(self, name, half, phase, raw):
        self.name, self.half, self.phase = name, half, phase
        self.n = len(raw)//6
        require(6*self.n == len(raw), "Incomplete clock")
        self.ui, self.uo, self.data, self.oe, self.mid, self.rd = [raw[i::6] for i in range(6)]
        valid = {0, 12, 48, 60} if name == "host" else {0, 12}
        require(set(self.oe) <= valid and not self.oe[0] and not self.oe[-1], "Enable")
        self.line = self.data.translate(bytes(v >> 2 & 3 for v in range(256)))

    def fall(self, k):
        return self.phase + 2*k*self.half

    def drive(self, k):
        # State seen at sample k was launched on rising edge k-1.
        return self.fall(k)-self.half

    def sampled(self, t):
        # First rising-edge sample strictly after t, in local clock numbers.
        return (t-self.phase-self.half)//(2*self.half)+1

    def groups(self):
        return [(self.drive(a), self.drive(b), a, b, self) for a, b in intervals(self.oe, 12)]


def bus_times(host, device, saved):
    entries = []
    # Reset release is followed by twelve *host* rising edges. Chip
    # select begins at the first peripheral falling edge after those.
    idle = (host.drive(12)-device.phase)//(2*device.half)+1
    for side in (host, device):
        quiet = 12 if side is host else idle
        for row in spi(side.name[0], side.ui, side.uo, quiet=quiet):
            a, name, ticks, tx, _ = row
            end = a+(4*len(tx)+2)*ticks
            entries.append((side.fall(a), side.drive(end), row))
    previous = -1
    rows = []
    for a, b, row in sorted(entries):
        require(a > previous and b > a, "Overlapping controllers")
        previous = b
        rows.append(row)
    require(rows == saved, "Changed SPI samples")
    h = [r for r in rows if r[1] == "h"]
    d = [r for r in rows if r[1] == "d"]
    require(d[0][0]==idle, "First peripheral select phase")
    require(len(h) == 148 and h[-1][3] == "800f0f0000", "Wrong host plan")
    return h, d


def project(groups, side, mask, flight):
    """Project each constant drive interval onto BOTH receiver sample grids.

    Edges exactly tied with a transition see the old level. Therefore
    samples in (on, off] include the right endpoint and exclude the left.
    Return the minimum separation of a receive rising edge from a line
    transition during the other side's packets. Zero denotes an exact tie.
    """
    expect = bytearray([8])*(2*side.n)
    nearest, transitions, non_j, last = None, 0, 0, -1
    for on, off, a, b, who in groups:
        levels = who.line[a:b]
        require(set(levels) <= {0, 1, 2}, "Invalid USB level")
        if mask == (on, off):
            continue
        propagation = 0 if who is side else flight
        require(on+propagation >= last, "Drive seen during a local transmission")
        last = off+propagation
        for part in re.finditer(b"\x00+|\x01+|\x02+", levels):
            start = who.drive(a+part.start())+propagation
            stop = who.drive(a+part.end())+propagation
            left = (start-side.phase)//side.half+1
            right = (stop-side.phase)//side.half+1
            require(0 <= left < right <= len(expect), "Incomplete wire")
            level = levels[part.start()] << 2
            expect[left:right] = bytes([level])*(right-left)
            if level != 8:
                non_j += right-left
            if who != side and (part.start() or level != 8):
                delta = (start-side.phase-side.half) % (2*side.half)
                margin = min(delta, 2*side.half-delta)
                if nearest is None or margin < nearest["ticks"]:
                    nearest = dict(ticks=margin, clock=side.sampled(start), source=who.name,
                                   transition=start, level=level)
                transitions += 1
    return expect, dict(transitions=transitions, non_idle_samples=non_j, nearest=nearest)


def wire(groups, side, mask=None, flight=0):
    expect, result = project(groups, side, mask, flight)
    clear = bytes(i & ~64 for i in range(256)) if side.name == "device" else bytes(range(256))
    require(side.mid.translate(clear) == expect[::2], "Falling-edge input mismatch")
    require(side.rd.translate(clear) == expect[1::2], "Rising-edge input mismatch")
    require(result["nearest"] is not None and result["transitions"] > 0, "Missing peer")
    if flight:
        # Hold these actual transmission times fixed. This measures only
        # changed samples, excluding any change in the peer's response.
        immediate, _ = project(groups, side, mask, 0)
        result["shifted"] = {
            label: sum(x != y for x, y in zip(expect[k::2], immediate[k::2], strict=True))
            for k, label in enumerate(("falling", "rising"))
        }
    return result


def packet(a, b, who, control):
    if control:
        return decode_packet(who.line, who.name, a, b)
    # USB checker needs a J immediately before the first K. Outside
    # drive the physical pull-up supplies this level.
    samples = bytes([2])+who.line[a:b]
    p = usb(samples, 1, len(samples))
    k = p["first"]-1+a
    require(p["end"]-1+a == b and set(who.line[a:k]) <= {2}, "Incomplete packet")
    kind = p["kind"].upper()
    raw = bytes.fromhex(p["hex"])
    if kind in ("SOF", "IN"):
        value = int.from_bytes(raw[2:], "little") & 2047
    else:
        value = raw[2:-2].hex() if kind.startswith("DATA") else None
    return dict(source=who.name, name=kind, start=a, end=b, k=k, value=value)


def expected(reports, lost):
    order = packets_for("00"*8)[:62]
    for i, report in enumerate([None, None, None, 0, 0 if lost else None, 1, None]):
        order.extend([("host", "SOF", 17+i), ("host", "IN", 139)])
        if report is None:
            order.append(("device", "NAK", None))
        else:
            order.extend([("device", "DATA"+str(report), reports[report]), ("host", "ACK", None)])
    return order


def decode(groups, host, device, zero, reports, lost, flight=0):
    begin, stop, a, b, first = groups[0]
    require(first is host and a == zero+2 and first.line[a:b] == bytes([2, 2])+bytes(527999)+bytes([2])*4,
            "USB reset")
    script = expected(reports, lost)
    require(len(groups)-1 == len(script), f"Got {len(groups)-1} packets, expected {len(script)}")
    packets, gaps, ack_times = [], [], []
    last, silence = stop, stop
    previous = first
    ack = None
    for i, ((on, off, a, b, who), fields) in enumerate(zip(groups[1:], script, strict=True)):
        require(on >= last, "Simultaneous drive")
        p = packet(a, b, who, i < 62)
        require((p["source"], p["name"], p["value"]) == fields, f"Packet {i} {p}")
        t = who.drive(p["k"])
        gap = t-silence
        propagation = 0 if who is previous else flight
        require(gap-propagation >= 16*U, f"Short USB gap {i}")
        if who is device or p["name"] == "ACK":
            require(who is not previous and gap+propagation <= 60*U, f"Long USB gap {i}")
            gaps.append(gap)
        if p["name"] == "SOF":
            require(p["k"]-zero == (12+p["value"])*48000+12, "SOF drift")
        if p["name"] == "ACK" and i >= 62:
            ack_times.append(dict(start=a-zero, k=p["k"]-zero, end=b-zero,
                                  gap=gap, packet=i, report=packets[-1]["value"]))
            if len(ack_times) == 1 and lost:
                ack = (on, off)
        p.update(time=t, end_time=off)
        packets.append(p)
        last, silence = off, off - 8*who.half
        previous = who
    setup = [i for i, p in enumerate(packets) if p["name"]=="SETUP"]
    require(packets[setup[0]]["time"]-stop >= 2*U*480000 and
            packets[setup[2]]["time"]-packets[setup[1]+5]["end_time"] >= 2*U*96000, "Recovery")
    return packets, gaps, ack_times, ack


def service(host, device, hh, dd, run, packets, flight=0):
    switch, arm = run["switch"], run["armed"]
    require(run["host_idle"] == hh[-1][0]+252 and device.fall(switch)>packets[61]["end_time"]+flight,
            "Switch before configuration")
    require(set(host.ui[run["host_idle"]:]) == {1} and set(device.ui[arm:]) == {1},
            "SPI during data")
    pages = preload(dd, device.sampled(host.fall(hh[0][0])))
    live = [r for r in dd if host.drive(run["host_idle"]) < device.fall(r[0]) < device.fall(switch)]
    local = [dict(p, k=device.sampled(p["time"]+(flight if p["source"]=="host" else 0)))
             for p in packets[:62]]
    control_reads(live, local)
    margins = verify(local, live, 0)
    old = json.loads(decompress((BASE/"access.json.gz").read_bytes()))
    # The serialized switch has the same commands and read data.
    # Status on the first byte and fast-write MISO are not consumed.
    def serial(rows):
        return [[a-rows[0][0], who, rate, tx, rx[2:] if rate==8 else None] for a, who, rate, tx, rx in rows]
    tail = [r for r in dd if r[0]>=switch]
    require(len(tail)==82 and serial(tail)==serial(old[-82:]), "Different switch")
    require(0 <= tail[0][0]-switch < 6 and arm-tail[0][0]==31680 and tail[-1][0]+276==arm,
            "Switch phase or guard")
    return dict(preloaded=pages, words=sum(r["fifo_words"] for r in margins),
                control_slack=[r["margin"] for r in margins], phase=tail[0][0]-switch,
                change_clocks=arm-switch)


def incoming(device, zero, run):
    arm = run["armed"]
    require(not any(i & 64 for i in device.mid[:arm]+device.rd[:arm]), "Early network data")
    first = zero + 29*48000 + 12
    starts = [first-200, first+2*48000-200, first+5*48000-12000]
    require(len(run["slots"]) == 3 and arm<run["slots"][0], "Input slots")
    for h, d in zip([*starts, first+6*48000+6600], [*run["slots"], device.n], strict=True):
        require(device.fall(d-1) < 2*h*U <= device.fall(d), "Input or stop time")
    rd, mid = device.rd[arm:], device.mid[arm:]
    inputs = receive(rd, mid, arm, run["slots"])
    mask = bytes(v & 64 for v in range(256))
    raw = bytearray(len(rd)*2)
    raw[::2], raw[1::2] = mid.translate(mask), rd.translate(mask)
    require(sha256(raw).hexdigest()==run["gpio6"], "Input waveform")
    require([r["carried"] for r in inputs[1:]] == run["reports"], "Changed received report")
    return inputs


def outgoing(host, zero, acks, lost, reports):
    levels = host.data.translate(bytes((i>>4)&3 for i in range(256)))
    bursts = intervals(host.oe, 48)
    fresh = [acks[0], acks[-1]]
    require(len(acks)==2+int(lost) and len(bursts)==2, "Duplicate or missing send")
    outputs = []
    for ack, (a, b), report in zip(fresh, bursts, reports, strict=True):
        frame = network(levels, a, b, bytes.fromhex(report))
        require(frame.startswith("0200000000020200000000010800"), "Network address")
        require(ack["report"]==report and ack["k"]<a-zero<ack["end"]<b-zero, "Wrong ACK")
        require(set(levels[a+1:b-1]) == {1, 2}, "Silent preamble")
        overlap = ack["end"]-a+zero
        outputs.append(dict(report=report, fcs=frame[-8:], tx=[a-zero, b-zero], overlap=overlap,
                            visible=overlap-5))
    return outputs


def inspect(folder):
    require(__debug__, "Assertions required")
    run = json.loads((folder/"run.json").read_bytes())
    require(type(run["lost_ack"]) is bool and -5000 <= run["offset"] <= 5000 and
            0 <= run["phase"] < 2*(U+run["offset"]), "Clock settings")
    delay = run.get("delay_ps", 0)
    require(type(delay) is int and 0 <= delay <= 30000, "One-way delay")
    flight = delay*96
    driver = sha256((HERE/"clocks.cpp").read_bytes()).hexdigest() if "delay_ps" in run else FIRST_DRIVER
    commands = json.loads(decompress((folder/"access.json.gz").read_bytes()))
    require(len(commands) == run["accesses"] and run["source"] == driver,
            "Command count or simulator")
    sides = []
    for name in ("host", "device"):
        raw = decompress((folder/(name+".gz")).read_bytes())
        require(len(raw)==run[name+"_cycles"]*6 and sha256(raw).hexdigest()==run[name], "Recording")
        sides.append(Side(name, U, 0, raw) if name=="host" else Side(name, U+run["offset"], run["phase"], raw))
    host, device = sides
    require(host.drive(host.n) <= device.drive(device.n) < host.drive(host.n+1), "Clock end")
    hh, dd = bus_times(host, device, commands)
    zero = hh[-1][0]+242
    groups = sorted(host.groups()+device.groups(), key=lambda g:g[0])
    lost = run["lost_ack"]
    packets, gaps, acks, mask = decode(groups, host, device, zero, run["reports"], lost, flight)
    peer = dict(host=wire(groups, host, flight=flight), device=wire(groups, device, mask, flight))
    service_times = service(host, device, hh, dd, run, packets, flight)
    rx = incoming(device, zero, run)
    tx = outgoing(host, zero, acks, lost, run["reports"])
    cable = dict(flight_ticks=flight, local_gaps=[min(gaps)-flight, max(gaps)+flight]) if flight else {}
    return dict(origin=zero, period_ppm=run["offset"], phase=run["phase"], host=host.n,
                device=device.n, packets=len(packets), service=service_times,
                first_input_margin=run["slots"][0]-run["armed"],
                turnaround_ticks=[min(gaps), max(gaps)], ack=acks, missing=list(mask) if mask else None,
                receive=rx, send=tx, peer=peer, **cable)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    print(json.dumps(inspect(p.parse_args().folder), indent=2))
