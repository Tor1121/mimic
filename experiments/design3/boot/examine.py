# SPDX-License-Identifier: Apache-2.0
"""Reconstruct a cold-start transaction from two chip-boundary recordings."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"viewer"))
from decode import intervals, lsb, network, octets, usb_remainder  # noqa: E402

DEVICE = "120100020000000809120100000100000001"
CONFIG = "0902190001010080320904000001ff00000007058103080001"
PIDS = {0x2d: "SETUP", 0xe1: "OUT", 0x69: "IN", 0xa5: "SOF", 0xc3: "DATA0",
        0x4b: "DATA1", 0xd2: "ACK"}


def decode_packet(wire, output, start, end):
    k = wire.index(1, start, end)
    assert wire[start:k] == bytes([2])*(k-start)
    assert (end-k) % 4 == 0 and wire[end-12:end] == bytes(8) + bytes([2])*4
    bits = []
    last, ones = 2, 0
    for i in range(k, end-12, 4):
        level = wire[i]
        assert level in (1, 2) and wire[i:i+4] == bytes([level])*4, i
        bit = int(last == level)
        if ones == 6:
            assert not bit, i
        else:
            bits.append(bit)
        ones = ones+1 if bit else 0
        last = level
    assert ones < 6
    data = octets(bits)
    assert data[0] == 0x80 and data[1] in PIDS
    name = PIDS[data[1]]
    if name == "ACK":
        assert len(data) == 2
        value = None
    elif name.startswith("DATA"):
        assert 4 <= len(data) <= 12
        assert usb_remainder(bits[16:-16], 16, 0xa001) == lsb(bits[-16:])
        value = data[2:-2].hex()
    else:
        assert len(data) == 4 and usb_remainder(bits[16:27], 5, 0x14) == lsb(bits[27:])
        value = lsb(bits[16:27])
    return dict(source=output, name=name, value=value, start=start, k=k, end=end)


def expected(quick, report):
    """Literal standard requests and descriptor data, independent of startup.py."""
    entries = []
    def h(kind, data=None):
        entries.append(("host", kind, data))

    def d(kind, data=None):
        entries.append(("device", kind, data))

    def control(address, request, body=None):
        h("SETUP", address)
        h("DATA0", request)
        d("ACK")
        for i, data in enumerate([body[k:k+16] for k in range(0, len(body), 16)] if body else [""]):
            h("IN", address)
            d("DATA0" if i % 2 else "DATA1", data)
            h("ACK")
        if body:
            h("OUT", address)
            h("DATA1", "")
            d("ACK")

    recovery = 1 if quick else 11
    last = recovery + (1 if quick else 3)
    for n in range(recovery):
        h("SOF", n)
    control(0, "8006000100001200", DEVICE)
    control(0, "00050b0000000000")
    for n in range(recovery, last):
        h("SOF", n)
    control(11, "8006000200001900", CONFIG)
    control(11, "0009010000000000")
    if report is not None:
        h("SOF", last)
        h("IN", 11 | 1 << 7)
        d("DATA0", report)
        h("ACK")
    return entries


def boundary(raw, n, host):
    assert len(raw) % 16 == 0 and len(raw)//16 > n
    first = len(raw)-16*n
    flags = raw[first+4::16]
    assert not set(flags).difference((0,) if host else (0, 2, 12))
    if host:
        # Clock zero is the clock just after enable_in_sync(15).
        assert unpack_from("<BBI", raw, first-12) == (2, 0, 0x0f0f)
    assert not any(raw[first+1::16])
    pre_out, pre_oe = raw[first-6:-6:16], raw[first-4:-4:16]
    assert len(pre_out) == len(pre_oe) == n
    assert not set(pre_oe).difference((0, 12, 48, 60) if host else (0, 12))
    assert raw[-4] == 0
    result = dict(clocks=len(raw)//16, setup=first//16, setup_sha256=sha256(raw[:first]).hexdigest(),
                  replay_sha256=sha256(raw).hexdigest(), reads=flags.count(12), writes=flags.count(2))
    return result, raw[first::16], pre_out, pre_oe


def inspect(host, device, *, report, quick=False):
    assert __debug__, "run with assertions enabled"
    assert report is None or len(bytes.fromhex(report)) == 8
    frame, reset = (8192, 1) if quick else (48000, 11)
    last = (2 if quick else 14) + int(report is not None)
    duration = (reset+last)*frame + 7000
    hr, pin, ho, he = boundary(host, duration, True)
    dr, other, do, de = boundary(device, duration, False)
    assert other == pin and set(pin) == {0, 4, 8}
    # The same two inputs must be the resolved levels from the previous edge.
    assert all(not (a & b) and p == ((x if a & 12 else y if b else 8) & 12)
               for p, x, y, a, b in zip(pin, ho, do, he, de, strict=True))
    line = pin.translate(bytes(i>>2 for i in range(256)))
    spans = sorted((a, b, which) for which, bits in (("host", he), ("device", de))
                   for a, b in intervals(bits, 12))
    a, b, owner = spans.pop(0)
    assert (a, b, owner) == (2, reset*frame+7, "host")
    assert line[a:b] == bytes([2, 2])+bytes(reset*frame-1)+bytes([2])*4
    packets = [decode_packet(line, who, on, off) for on, off, who in spans]
    want = expected(quick, report)
    for i, (p, fields) in enumerate(zip(packets, want, strict=True)):
        assert (p["source"], p["name"], p["value"]) == fields, (i, p, fields)
    gaps, device_gaps, ack_gaps = [], [], []
    for prev, curr in zip(packets, packets[1:]):
        gap = curr["k"] - (prev["end"] - 4)
        assert gap >= 8
        gaps.append(gap)
        if curr["source"] == "device":
            assert gap <= 30
            device_gaps.append(gap)
        if curr["source"] == "host" and curr["name"] == "ACK":
            assert gap <= 30
            ack_gaps.append(gap)
    sof = [p["k"] for p in packets if p["name"] == "SOF"]
    assert sof == [(reset+1+i)*frame+12 for i in range(last)], sof
    requests = [i for i, p in enumerate(packets) if p["name"] == "SETUP"]
    after_reset = packets[requests[0]]["k"] - (b-4)
    after_address = packets[requests[2]]["k"] - packets[requests[1]+5]["end"]
    if not quick:
        assert reset*frame-1 >= 480000 and after_reset >= 480000 and after_address >= 96000
    tx = intervals(he, 48)
    assert len(tx) == int(report is not None)
    verdict = dict(clock_hz=48_000_000, accelerated=quick, session=duration, host=hr, device=dr,
                   se0=[4, b-4], reset_recovery=after_reset, address_recovery=after_address,
                   sof_k=sof, setup_k=[packets[i]["k"] for i in requests], packet_count=len(packets),
                   device_gaps=device_gaps, host_ack_gaps=ack_gaps, min_gap=min(gaps))
    if tx:
        (on, off), = tx
        levels = ho.translate(bytes((i>>4)&3 for i in range(256)))
        raw = network(levels, on, off, bytes.fromhex(report))
        assert raw.startswith("0200000000020200000000010800")
        assert packets[-1]["start"] <= on < packets[-1]["end"] <= off
        verdict.update(report=report, ethernet=[on, off], frame=raw, ack_end=packets[-1]["end"],
                       overlap=packets[-1]["end"]-on)
    return verdict, packets


def read(path):
    data = path.read_bytes()
    return gzip.decompress(data) if data.startswith(b"\x1f\x8b") else data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", type=Path)
    parser.add_argument("device", type=Path)
    parser.add_argument("--report", help="Eight data bytes as hex. Omit only for the 25-tick control.")
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--packets", action="store_true")
    args = parser.parse_args()
    receipt, packets = inspect(read(args.host), read(args.device), quick=args.quick, report=args.report)
    if args.packets:
        receipt["packets"] = packets
    print(json.dumps(receipt, indent=2))
