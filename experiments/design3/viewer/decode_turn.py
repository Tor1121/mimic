# SPDX-License-Identifier: Apache-2.0
"""Read both directions from a replay, without either peer, assembler or chip model."""
import argparse
from base64 import b64decode, b64encode
from binascii import crc32
from gzip import decompress
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from struct import iter_unpack, unpack
import zlib

from decode import checksum, intervals, lsb, octets, usb_remainder

HERE = Path(__file__).resolve().parent
SCENARIOS = dict(clean=None, new_report=None, new_reply=None,
                 bad_crc="usb_crc", bad_udp="udp", lost_ack="no_ack")
PREAMBLE = bytes.fromhex("55555555555555d5")
RECORD = "<HHBBIHB3x"


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def tape(case):
    packed = b64decode(case["tape"], validate=True)
    raw = zlib.decompress(packed)
    check(len(raw) == 16*case["replay_clocks"] and sha256(raw).hexdigest() == case["replay_sha256"],
          "Invalid replay digest or length")
    arm, n = case["setup"], case["clocks"]
    check(arm > 0 and n == 10240 and case["replay_clocks"] == arm+n+3, "Unexpected service time")
    check(sha256(raw[:arm*16]).hexdigest() == case["setup_sha256"], "Setup changed")
    events = list(iter_unpack(RECORD, raw))
    check(events[-3:] == [(8, 0, 12, a, case[k], events[-3+j][5], events[-3+j][6])
                         for j, (a, k) in enumerate(((4, "irq"), (3, "flevel"), (29, "pending")))],
          "Unmatched readback")
    result = bytearray()
    for i in range(arm, arm+n):
        pads, mid, flags, addr, value, _, _ = events[i]
        check((flags, addr, value) == (1, 0, 0), "Host access during exchange")
        # Recording outputs follow the rising edge. A peer uses the prior outputs.
        out, oe = events[i-1][-2:]
        check(oe in (0, 12, 48, 60), "Unpaired output")
        check((mid ^ pads) & ~64 == 0 and not (pads ^ out) & oe, "Conflicting levels")
        check(pads & 131 == (i-arm < 4) and (pads & 48) == (out & oe & 48), "Changed launch or TX pins")
        result.extend((mid, pads, out, oe))
    return result


def read_usb(wire, a, b):
    """Read a single driven interval, including the final stuffed bit when required."""
    k = wire.index(1, a, b)
    check(0 <= k-a <= 4 and wire[a:k] == bytes([2])*(k-a), "USB lead")
    check((b-k) % 4 == 0 and wire[b-12:b] == bytes(8)+b"\x02"*4, "USB EOP")
    bits = []
    prev, ones = 2, 0
    for i in range(k, b-12, 4):
        level = wire[i]
        check(level in (1, 2) and wire[i:i+4] == bytes([level])*4, "USB cell")
        bit = int(prev == level)
        if ones < 6:
            bits.append(bit)
        else:
            check(bit == 0, "Missing USB stuffing")
        ones = ones+1 if bit else 0
        prev = level
    check(ones != 6 and len(bits) % 8 == 0, "Incomplete USB cell")
    data = octets(bits)
    check(data[:1] == b"\x80" and len(data) >= 2, "USB sync")
    pid = data[1]
    packet = {0x69: "IN", 0xe1: "OUT", 0xd2: "ACK", 0xc3: "DATA0"}.get(pid)
    check(packet, "USB PID")
    valid = True
    if packet in ("IN", "OUT"):
        check(len(data) == 4 and lsb(bits[16:27]) == 11 | 1 << 7, "USB endpoint")
        check(usb_remainder(bits[16:27], 5, 0x14) == lsb(bits[27:]), "USB token CRC")
    elif packet == "ACK":
        check(len(data) == 2, "Long handshake")
    else:
        check(len(data) == 12, "USB data length")
        valid = usb_remainder(bits[16:-16], 16, 0xa001) == lsb(bits[-16:])
    return packet, k, data[1:], valid


def packets(pads, oe):
    wire = bytes(v >> 2 & 3 for v in pads)
    blocks = intervals(oe, 12)
    # A peer burst starts at K. Infer its stop from two SE0 bit times and one J.
    t = 0
    result = []
    actors = bytearray(len(wire))
    while t < len(wire) or blocks:
        k = wire.find(b"\x01", t)
        if k < 0:
            check(not blocks and wire[t:] == b"\x02"*(len(wire)-t), "Non-idle USB tail")
            break
        chip = bool(blocks and blocks[0][0] <= k)
        if chip:
            a, b = blocks.pop(0)
        else:
            a = k
            b = wire.index(0, k)+12
            check((not blocks or b <= blocks[0][0]) and b <= len(wire), "USB overlap")
            actors[a:b] = b"\x01"*(b-a)
        check(t <= a and wire[t:a] == b"\x02"*(a-t), "USB gap")
        name, first, data, valid = read_usb(wire, a, b)
        check(valid or not chip, "Chip sent a damaged packet")
        result.append(dict(driver="chip" if chip else "peer", packet=name if valid else "damaged DATA",
                           start=a, k=first, stop=b, bytes=data.hex() if valid else ""))
        t = b
    return result, actors


def tx_frame(levels):
    check(levels[0] == 0, "Missing TX enable")
    stop = levels.index(0, 1)
    check(not any(levels[stop:]), "Trailing TX pulses")
    count = round((stop-1)*5/24)-3
    check(count == 82*8, "Wrong TX length")
    half = []
    for j in range(2*count+6):
        a = (j*12+2)//5+1
        b = ((j+1)*12+2)//5+1
        check(levels[a] in (1, 2) and levels[a:b] == bytes([levels[a]])*(b-a), "TX half bit")
        half.append(levels[a])
    check(b == stop and half[-6:] == [1]*6, "TX end pulse")
    check(all(x ^ y == 3 for x, y in zip(half[::2][:-3], half[1::2][:-3])), "TX polarity")
    wire = octets([x & 1 for x in half[1:-6:2]])
    check(wire[:8] == PREAMBLE, "TX preamble")
    return wire[8:]


def rx_frame(raw):
    """Identify the mid-bit transitions using the observed positive tail pulse.

    Two samples per clock. A sender at +100 ppm has 9.59904 samples per bit.
    Each edge can move by 5 ns. Every recorded edge must have an explanation.
    """
    signal = [raw[i+j] >> 6 & 1 for i in range(0, len(raw), 4) for j in (0, 1)]
    edges = [i for i in range(1, len(signal)) if signal[i] != signal[i-1]]
    if not edges:
        check(not any(signal), "RX stuck high")
        return None
    period = 9.6/1.0001
    end = edges.pop()
    n = round((end-edges[0])/period-2.5)
    check(n == 72*8 and not signal[end], "RX length or end pulse")
    # The last falling edge has no jitter. The signal is sampled first at
    # -1/2 clock. Use the centre of that quantisation bin to fit the phase.
    origin = end-.5 - (n+3)*period
    start = round((origin-1)/2)
    center = 0
    bits = []
    for edge in edges:
        unit = round((edge-origin)*2/period)
        check(0 <= unit <= 2*n and abs(edge-origin-unit*period/2) < 1.55, "Unexpected RX edge")
        if unit % 2:
            check(unit == 2*center+1, "Missing RX transition")
            bits.append(signal[edge])
            center += 1
    check(center == n, "Truncated RX")
    expected = [2*i+1 for i in range(n)]
    expected.extend(2*i for i in range(1, n) if bits[i] == bits[i-1])
    if not bits[-1]:
        expected.append(2*n)
    check(sorted(expected) == [round((e-origin)*2/period) for e in edges], "RX boundary or polarity")
    wire = octets(bits)
    check(wire[:8] == PREAMBLE and not signal[0], "RX preamble")
    stop = start + ceil((4.7 + n*100/1.0001)*48/1000)
    return dict(start=start, stop=stop, bytes=wire[8:].hex())


def datagram(frame, returning, bad_udp=False, ip_id=0):
    """Check the external format without generating the expected packet."""
    check(crc32(frame[:-4]) == int.from_bytes(frame[-4:], "little"), "Ethernet FCS")
    check(frame[12:14] == b"\x08\x00", "Ethertype")
    host, peer = (2, 1) if returning else (1, 2)
    for i, expected in enumerate((peer, host)):
        check(frame[6*i:6*i+6] == bytes((2, 0, 0, 0, 0, expected)), "MAC address")
    ip, udp = frame[14:34], frame[34:-4]
    check(ip[0:2] == b"\x45\x00" and ip[4:6] == ip_id.to_bytes(2, "big")
          and ip[6:10] == bytes.fromhex("40004011")
          and int.from_bytes(ip[2:4], "big") == 20+len(udp) and checksum(ip), "IPv4 header")
    check(ip[12:] == bytes((192, 0, 2, host, 192, 0, 2, peer)), "IPv4 address")
    src, dst, length, code = unpack("!4H", udp[:8])
    check((src, dst) == (46000+1000*host, 46000+1000*peer), "UDP port")
    check(code and length == len(udp), "UDP length or checksum absent")
    good = checksum(ip[12:]+b"\x00\x11"+udp[4:6]+udp)
    check(good != bad_udp, "Unexpected UDP checksum")
    check(udp[8:-16] == bytes.fromhex("0108" if returning else "010854580413ad49fbec52b6"),
          "Format or marker")
    tail = udp[-16:]
    check(all(tail[i] ^ tail[i+4] == 255 for i in (0, 1, 2, 3, 8, 9, 10, 11)), "Bad mirror")
    return tail[:4]+tail[8:12]


def trace(case, expected_rows=None):
    raw = tape(case)
    mid, pads, oe = raw[0::4], raw[1::4], raw[3::4]
    usb, actors = packets(pads, oe)
    wire = bytes(v >> 2 & 3 for v in pads)
    samples, changes = bytearray(), []
    for i, actor in enumerate(actors):
        entries = [*raw[4*i:4*i+4], actor]
        samples.extend(entries)
        if not changes or entries != changes[-1][1:]:
            changes.append([i, *entries])
    check(sha256(samples).hexdigest() == case["pins_sha256"], "Different package signals")
    if expected_rows is not None:
        check(changes == expected_rows, "Model wire changes do not match the replay")
    check(usb == case["usb"], "Wrong USB descriptor")
    fault = case["fault"]
    service = case["name"] == "kernel"
    check(("kernel" in case) == service, "Changed endpoint")
    check(fault == (None if service else SCENARIOS[case["name"]]), "Wrong injection")
    count = {"usb_crc": 2, "udp": 3, "no_ack": 5, None: 6}[fault]
    schedule = ["IN", "damaged DATA" if fault == "usb_crc" else "DATA0", "ACK", "OUT", "DATA0", "ACK"]
    check([p["packet"] for p in usb] == schedule[:count], "Wrong USB sequence")
    check([p["driver"] for p in usb] == ["chip", "peer", "chip", "chip", "chip", "peer"][:count],
          "Wrong USB direction")
    for i in (1, 2, 4, 5):
        if i < count:
            check(8 <= usb[i]["k"]-usb[i-1]["stop"]+4 <= 30, "USB response time")
    _, _, message, valid = read_usb(wire, usb[1]["start"], usb[1]["stop"])
    check(message[1:-2].hex() == case["request"] and valid == (fault != "usb_crc"), "Wrong USB report")
    if fault == "usb_crc":
        bits = [(d >> i) & 1 for d in message[1:-2] for i in range(8)]
        check(int.from_bytes(message[-2:], "little") ^ usb_remainder(bits, 16, 0xa001) == 0x8000,
              "Unexpected USB damage")
    tx = intervals(oe, 48)
    rx = rx_frame(raw)
    check(rx == case["rx"], "Wrong RX timing or frame")
    overlap = intervals(bytes(int(v == 60) for v in oe), 1)
    check(case["overlap"] == overlap, "Wrong simultaneous drive")
    if count == 2:
        check(not tx and not case["tx"] and rx is None and not overlap, "Forwarded a bad USB report")
    else:
        (a, b), = tx
        frame = tx_frame(bytes(x >> 4 & 3 for x in pads[a:b]))
        check(case["tx"] == dict(start=a, stop=b, bytes=frame.hex()), "Wrong TX frame")
        check(datagram(frame, False) == message[1:-2], "USB to Ethernet mismatch")
        check(overlap == [[a, usb[2]["stop"]]] and a >= usb[2]["start"], "Lost ACK overlap")
        check(rx and rx["start"] == b+510, "Independent reply gap")
        ident = 0
        if service:
            app = case["kernel"]
            ident = app["ip_id"]
            check(app["response"] == rx["bytes"][:-8], "Frame from the socket changed")
            check(app["socket"] == case["request"] and app["answer"] == case["reply"], "Socket data")
            check(app["answer"] == bytes(x ^ 165 for x in message[1:-2][::-1]).hex(), "Application reply")
            check(app["counters"] == {"InDatagrams": 1, "OutDatagrams": 1, "InCsumErrors": 1},
                  "Kernel packet accounting")
        contents = datagram(bytes.fromhex(rx["bytes"]), True, fault == "udp", ident)
        check(contents.hex() == case["reply"], "Wrong reply")
        if count >= 5:
            check(rx["stop"] < usb[3]["start"], "Answered before receiving the reply")
            check(bytes.fromhex(usb[4]["bytes"])[1:-2] == contents, "Ethernet to USB mismatch")
    check(case["completed"] == (count == 6) == bool(case["irq"] & 2), "Wrong completion")
    check(not case["pending"] and bool(case["irq"] & 64) == bool(fault), "Unexpected fault state")
    if not fault:
        check(not case["flevel"], "Undrained queue")
    return changes


def check_all(cases):
    check([case["name"] for case in cases] == list(SCENARIOS), "Missing or reordered control")
    check(len({case["setup_sha256"] for case in cases}) == 1, "Changed setup across runs")
    check(len({case["replay_sha256"] for case in cases}) == 6, "Repeated replay")
    check(all(case["rtl_matches"] == 2 for case in cases), "Missing RTL match")
    a, b, c, *rest = cases
    check(a["request"] != b["request"] and a["reply"] == b["reply"]
          and a["request"] == c["request"] and a["reply"] != c["reply"], "Not independently varied")
    check(all(s["request"] == a["request"] and s["reply"] == a["reply"] for s in rest),
          "Control changed more than the injected event")
    check(a["tx"]["bytes"] == c["tx"]["bytes"] != b["tx"]["bytes"], "TX not request dependent")
    check(a["rx"]["bytes"] == b["rx"]["bytes"] != c["rx"]["bytes"], "RX did not vary")


def pack(wires, folder):
    source = json.loads(wires.read_bytes())
    check(source["format"] == 1 and source["clock_hz"] == 48_000_000 and
          source["columns"] == ["clock", "mid", "pads", "out", "oe", "peer"], "Unknown recording")
    result = source["cases"]
    check_all(result)
    for case in result:
        file = folder/(case["replay_sha256"]+".gz")
        check(file.parent == folder, "Unexpected filename")
        case["tape"] = b64encode(zlib.compress(decompress(file.read_bytes()), 9)).decode()
        trace(case, case.pop("rows"))
    return result


def socket_capture(folder=HERE.parent/"loop"):
    """A separate run with a longer verifier and an actual UDP socket."""
    doc = json.loads((folder/"kernel.json").read_bytes())
    check(doc["format"] == 1 and doc["clock_hz"] == 48_000_000
          and doc["columns"] == ["clock", "mid", "pads", "out", "oe", "peer"], "Socket recording")
    case, = doc["cases"]
    check(case["name"] == "kernel" and case["setup"] == 2280 and case["rtl_matches"] == 2
          and case["rtl"] == ["C2", "D2"], "Socket run provenance")
    name = case["replay_sha256"]
    check(name == "b2a68ca0b1717e27e4f5976ba4689c582e5bb844c570f4480ab40a3d147198a3",
          "Expected the archived kernel run")
    gz = (folder/(name+".gz")).read_bytes()
    check(sha256(gz).hexdigest() == case["gzip_sha256"], "Altered kernel tape")
    case["tape"] = b64encode(zlib.compress(decompress(gz), 9)).decode()
    trace(case, case.pop("rows", None))
    return case


def read(path):
    cases = json.loads(path.read_bytes())
    check_all(cases)
    for case in cases:
        trace(case)
    return cases


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Keep Python assertions enabled")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("wires", type=Path)
    p.add_argument("tapes", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    captures = pack(args.wires, args.tapes)
    with args.out.open("x") as f:
        json.dump(captures, f, indent=2)
        f.write("\n")
    for case in read(args.out):
        print(case["name"], case["clocks"], case["completed"], case["overlap"])
