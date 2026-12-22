# SPDX-License-Identifier: Apache-2.0
"""Check the model recording independently. No chip, PIO or packet library."""
from binascii import crc32
from hashlib import sha256
from itertools import groupby
from struct import unpack


def lsb(bits):
    return sum(x << i for i, x in enumerate(bits))


def octets(bits):
    assert len(bits) % 8 == 0
    return bytes(lsb(bits[i:i+8]) for i in range(0, len(bits), 8))


def usb_remainder(bits, width, polynomial):
    mask = (1 << width) - 1
    c = mask
    for bit in bits:
        c = (c >> 1) ^ (polynomial if (bit ^ c) & 1 else 0)
    return c ^ mask


def usb(line, start, end):
    """Locate packet boundaries from K and SE0. Remove stuffing before CRC."""
    i = line.index(1, start, end)
    first, prev, ones = i, 2, 0
    bits, markers = [], []
    while i < end and line[i] != 0:
        assert line[i] in (1, 2) and line[i:i+4] == bytes([line[i]]) * 4
        data = int(prev == line[i])
        if ones == 6:
            assert not data, "missing stuffed bit"
        else:
            if len(bits) % 8 == 0:
                markers.append(i)
            bits.append(data)
        ones = ones + 1 if data else 0
        prev = line[i]
        i += 4
    markers.append(i)
    assert line[first-1] == 2 and line[i:i+12] == bytes(8) + b"\x02" * 4
    raw = octets(bits)
    assert raw[0] == 0x80 and (raw[1] ^ raw[1] >> 4) & 15 == 15
    kind = {0xa5: "sof", 0x69: "in", 0xc3: "DATA0", 0x4b: "DATA1", 0xd2: "ack"}[raw[1]]
    if kind in ("sof", "in"):
        assert len(raw) == 4
        assert usb_remainder(bits[16:27], 5, 0x14) == lsb(bits[27:])
    elif kind == "ack":
        assert len(raw) == 2
    else:
        assert len(raw) == 12
        assert usb_remainder(bits[16:-16], 16, 0xa001) == lsb(bits[-16:])
    return dict(kind=kind, first=first, end=i+12, markers=markers, hex=raw.hex())


def checksum(data):
    assert len(data) % 2 == 0
    return sum(unpack(">" + "H" * (len(data) // 2), data)) % 65535 == 0


def network(lines, start, end, report):
    """Sample both half-bits on a 12/5 clock grid, from the preamble."""
    line = lines[start:end]
    assert len(line) == 3088 and line[0] == line[-1] == 0
    assert set(line[1:-1]) == {1, 2}
    half = [line[(12*i+10)//5] for i in range(1280)]
    assert all(a ^ b == 3 for a, b in zip(half[::2], half[1::2]))
    wire = octets([int(a == 2) for a in half[::2]])
    assert wire[:8] == b"\x55"*7 + b"\xd5"
    frame = wire[8:]
    assert crc32(frame[:-4]) == int.from_bytes(frame[-4:], "little")
    assert frame[12:14] == b"\x08\x00"
    ip, udp = frame[14:34], frame[34:-4]
    assert ip[0] == 0x45 and ip[9] == 17 and checksum(ip)
    assert int.from_bytes(ip[2:4], "big") == 20 + len(udp)
    src, dst, length, check = unpack(">4H", udp[:8])
    assert length == len(udp) and check != 0 and (src, dst) == (47000, 48000)
    assert checksum(ip[12:20] + b"\x00\x11" + udp[4:6] + udp)
    assert udp[8:18] == b"\x01\x08MIMIC\x01\x0b\x01"
    assert udp[18:22] + udp[26:30] == report
    assert all((a ^ b) == 255 for a, b in zip(report, udp[22:26] + udp[30:34], strict=True))
    return frame.hex()


def intervals(states, mask):
    first = 0
    result = []
    for active, block in groupby(states, key=lambda v: bool(v & mask)):
        n = len(list(block))
        if active:
            result.append([first, first+n])
        first += n
    return result


def decode(trace):
    assert trace["version"] == 1 and trace["clock_hz"] == 48_000_000
    assert all(0 < n <= trace["samples"] and oe in (0, 12, 48, 60)
               for n, p, oe, out in trace["runs"])
    raw = b"".join(bytes((p, oe, out))*n for n, p, oe, out in trace["runs"])
    assert len(raw) == 3*trace["samples"] == 3*148268
    assert sha256(raw).hexdigest() == trace["sha256_pads_oe_out"]
    enables = raw[1::3]
    levels = [(p & ~oe) | (out & oe) for p, oe, out in zip(raw[::3], enables, raw[2::3])]
    data = bytes(x >> 2 & 3 for x in levels)
    tx = bytes(x >> 4 & 3 for x in levels)
    groups = intervals(enables, 12)
    frames = intervals(enables, 48)
    assert len(groups) == 9 and len(frames) == 2 and len(trace["polls"]) == 3
    assert len(set(groups[3*i][0]-48000*i for i in range(3))) == 1
    decoded, t, expected, previous = [], 0, "DATA0", None
    for index, row in enumerate(trace["polls"]):
        records = []
        for _ in range(4):
            p = usb(data, t, len(data))
            assert all(d == 2 for d in data[t:p["first"]])
            t = p["end"]
            records.append(p)
        sof, token, reply, ack = records
        assert [x["kind"] for x in records] == ["sof", "in", row["pid"], "ack"]
        for rec, name, interval in zip((sof, token, ack), ("sof", "in", "ack"), groups[3*index:3*index+3]):
            assert rec["first"] == row[name+"_K"] and interval[1] == rec["end"]
            assert rec["first"] - interval[0] == (1 if name == "ack" else 2)
            if name != "ack":
                assert interval == [row[name+"_enable"], row[name+"_release"]]
        assert (int.from_bytes(bytes.fromhex(sof["hex"])[2:], "little") & 2047) == row["frame"]
        assert (int.from_bytes(bytes.fromhex(token["hex"])[2:], "little") & 2047) == 11 + (1 << 7)
        assert reply["first"] == row["data_K"] and reply["end"] == row["data_release"]
        assert ack["end"] == row["usb_release"]
        assert ack["first"] - (reply["end"]-4) == row["ack_gap"]
        report = bytes.fromhex(reply["hex"])[2:-2]
        assert report.hex() == row["report"]
        repeat = reply["kind"] != expected
        assert repeat == row["duplicate"]
        last = groups[3*index+3][0] if index != 2 else len(data)
        events = [(a, b) for a, b in frames if sof["first"] <= a < last]
        assert len(events) == int(not repeat)
        if repeat:
            assert report == previous and "ethernet_hex" not in row and "both_enabled" not in row
        else:
            previous = report
            expected = "DATA1" if expected == "DATA0" else "DATA0"
            (a, b), = events
            assert (a, b) == (row["ethernet_enable"], row["ethernet_release"])
            assert ack["first"] < a < ack["end"] < b < last
            assert [a, ack["end"]] == row["both_enabled"]
            assert network(tx, a, b, report) == row["ethernet_hex"]
        decoded.append(records)
    assert set(data[t:]) == {2}
    return decoded
