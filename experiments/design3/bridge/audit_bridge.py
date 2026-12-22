# SPDX-License-Identifier: Apache-2.0
"""Decode both chip-boundary recordings with no PIO code, packet generator or chip model."""
from argparse import ArgumentParser
from binascii import crc32
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "boot"))
from examine import inspect as boot, read
from decode import checksum, intervals, network, octets, usb


def digest(data):
    return sha256(data).hexdigest()


def bus_word(data, clock):
    return unpack_from("<BBI", data, 16*clock + 4)


def preload(device, setup):
    """All 32 pages, before endpoint zero. Never supply any store data during service."""
    pointer = 0
    words = bytearray()
    for page in range(32):
        assert bus_word(device, pointer) == (2, 0x1b, 32*page)
        pointer += 2
        for _ in range(32):
            op, addr, value = bus_word(device, pointer)
            assert (op, addr) == (2, 0x1c)
            words.extend(value.to_bytes(2, "little"))
            pointer += 2
    assert pointer < setup and set(device[20:16*pointer:32]) == {0}
    assert not set(device[16*pointer+5::16]) & {0x1b, 0x1c}
    return digest(words)


def decode_input(samples, slot, bad):
    """Sample both Manchester halves, then account for *every* transition.

    Units are ps. Nominal edge times are independent of the source phase
    drift and random jitter. Up to 5.8 ns drift plus 5 ns jitter and one
    10.417 ns sample interval cover the 576-bit preamble and packet.
    """
    assert len(samples) == 6000 and samples[0] == samples[-1] == 0
    halves = [samples[(504700 + i*50000 + 25000 + 5208)//10417] for i in range(1152)]
    assert all(a ^ b == 1 for a, b in zip(halves[::2], halves[1::2]))
    want = []
    prev = 0
    for i, bit in enumerate(halves + [1]*6 + [0]):
        if bit != prev:
            want.append(504700 + i*50000)
        prev = bit
    got = [i*10417 for i in range(1, 6000) if samples[i] != samples[i-1]]
    assert len(got) == len(want)
    assert all(-11000 <= actual - nominal <= 21417 for actual, nominal in zip(got, want))
    packet = octets(halves[1::2])
    assert packet[:8] == b"\x55"*7 + b"\xd5"
    frame = packet[8:]
    assert crc32(frame[:-4]) == int.from_bytes(frame[-4:], "little")
    assert frame[:18].hex() == "02000000000102000000000208004500002e"
    assert frame[20:24].hex() == "40004011" and checksum(frame[14:34])
    assert frame[26:40].hex() == "c0000202c0000201bb80b798001a"
    assert frame[40:42] != bytes(2) and frame[42:52] == b"MIMIC-RX\x01\x08"
    udp = frame[26:34] + bytes.fromhex("0011001a") + frame[34:-4]
    assert checksum(udp) != bad
    report = bytearray(frame[52:60])
    if bad:
        report[1] ^= 1
        assert checksum(udp[:-8] + report)
    return dict(raw=frame.hex(), id=frame[18:20].hex(), udp_valid=not bad, transitions=len(got),
                window=[slot, slot+3000], first_high=slot+got[0]//20834, carried=frame[52:60].hex(),
                recovered=bytes(report).hex())


def receive(rd, mid, arm, starts):
    line = bytearray(2*len(rd))
    table = bytes(x >> 6 & 1 for x in range(256))
    line[::2], line[1::2] = mid.translate(table), rd.translate(table)
    result, prev = [], 0
    for i, start in enumerate(starts):
        a = (start-arm)*2
        assert prev <= a and not any(line[prev:a])
        result.append(decode_input(line[a:a+6000], start, i == 0))
        prev = a+6000
    assert not any(line[prev:])
    assert [r["id"] for r in result] == ["6ce7", "94ba", "b2a3"]
    assert result[0]["recovered"] == result[1]["carried"]
    return result


def directions(trace, first, host):
    pre = 16*first
    enable = trace[pre-4:-4:16]
    output = trace[pre-6:-6:16]
    assert not set(enable).difference((0, 12, 48, 60) if host else (0, 12))
    assert trace[-4] == 0
    return output, enable


def packet(line, spans, source, kind):
    a, b, who = spans.pop(0)
    assert source == who, (a, source, who)
    p = usb(line, a, b)
    assert p["kind"] == kind and p["end"] == b, (a, kind, p)
    assert all(x == 2 for x in line[a:p["first"]])
    raw = bytes.fromhex(p["hex"])
    value = int.from_bytes(raw[2:], "little") & 2047 if kind in ("in", "sof") else raw[2:-2].hex()
    return dict(source=source, kind=kind, start=a, k=p["first"], end=b, value=value)


def transfers(line, enables, first, period, reports, lose):
    spans = sorted((a, b, who) for who, active in zip(("host", "device"), enables)
                   for a, b in intervals(active, 12))
    bursts = intervals(enables[0], 48)
    # At a shortened frame period an extra poll may precede publication.
    start_number = 14 if period == 48000 else 2
    order = [None, None, None, 0, 0 if lose else None, 1, None]
    if period != 48000:
        order[5:5] = [None, None]
    rows, packets, missing = [], [], None
    for i, offer in enumerate(order):
        sof = packet(line, spans, "host", "sof")
        tok = packet(line, spans, "host", "in")
        assert sof["k"] == first+i*period and sof["value"] == start_number+i, (i, sof)
        assert tok["k"] == sof["k"]+323 and tok["value"] == (11 | 1 << 7), tok
        response = packet(line, spans, "device", "nak" if offer is None else "DATA" + str(offer))
        gap = response["k"] - tok["end"] + 4
        assert gap == (18 if offer is None else 20), (response, gap)
        row = dict(sof=sof, token=tok, response=response, gap=gap)
        packets.extend((sof, tok, response))
        if offer is not None:
            assert response["value"] == reports[offer]
            ack = packet(line, spans, "host", "ack")
            packets.append(ack)
            fresh = i != 4
            ack_gap = ack["k"] - response["end"] + 4
            assert ack_gap == (19 if fresh else 18)
            row.update(ack=ack, ack_gap=ack_gap, fresh=fresh)
            if fresh:
                on, off = bursts.pop(0)
                assert ack["start"] <= on < ack["end"] < off
                assert 62 <= ack["end"] - on <= 65
                row.update(tx=[on, off], overlap=ack["end"]-on)
            if lose and i == 3:
                missing = ack["start"], ack["end"]
        rows.append(row)
    assert not spans and not bursts and bool(missing) == lose
    assert all(b["k"] >= a["end"]+4 for a, b in zip(packets, packets[1:]))
    return rows, packets, missing


def inspect(host, device, *, quick=False, lose=True, packets_out=None):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert len(host) % 16 == len(device) % 16 == 0
    period, reset, count, last = (8192, 1, 2, 7) if quick else (48000, 11, 14, 5)
    boot_end = (reset+count)*period + 7000
    first = (reset+count+1)*period + 12
    stop = first+(last+1)*period+6600
    n = stop + 3
    hbase, dbase = len(host)//16-n, len(device)//16-n
    assert hbase > 0 and dbase > 0
    control, turns = boot(host[:16*(hbase+boot_end)], device[:16*(dbase+boot_end)],
                          report=None, quick=quick)
    assert len(turns) == (47 if quick else 59) and turns[-1]["name"] == "ACK"
    assert turns[-1]["end"] < boot_end
    staged = preload(device, dbase)
    assert set(host[16*hbase+4::16]) == {0}
    flags = device[16*dbase+4::16]
    arm = flags.index(1)
    handoff = flags[boot_end:arm]
    assert arm < first-200 and handoff and set(handoff) <= {0, 2, 12}
    assert bus_word(device, dbase+boot_end+handoff.rindex(2)) == (2, 0, 15)
    assert flags[arm:stop] == bytes([1])*(stop-arm)
    assert [bus_word(device, dbase+stop+i) for i in range(3)] == [
        (12, 0x04, 0x80), (12, 0x03, 1 << 24), (12, 0x1d, 0)]
    h, d = (hbase+boot_end)*16, (dbase+boot_end)*16
    assert not any(host[h+1::16]) and not any(device[d+1::16]) and not any(device[d+3::16])
    assert not any(host[h+2::16])
    pin, other, mid = host[h::16], device[d::16], device[d+2::16]
    ho, he = directions(host, hbase+boot_end, True)
    do, de = directions(device, dbase+boot_end, False)
    assert len(pin) == len(ho) == len(do) == len(de) == len(he) == len(other) == len(mid)
    assert all(not (a & b) and p == ((x if a & 12 else y if b else 8) & 12)
               for p, x, y, a, b in zip(pin, ho, do, he, de))
    assert set(pin) == {0, 4, 8}
    delta = arm-boot_end
    assert other[:delta] == pin[:delta] == bytes([8])*delta and not any(mid[:delta])
    assert not any(mid[-3:]) and other[-3:] == pin[-3:] == bytes([8])*3
    starts = [first-200, first+2*period-200, first+last*period-12000]
    incoming = receive(other[delta:-3], mid[delta:-3], arm, starts)
    reports = [r["carried"] for r in incoming[1:]]
    line = pin.translate(bytes(i >> 2 for i in range(256)))
    rows, packets, missing = transfers(line, (he, de), first-boot_end, period, reports, lose)
    expected = bytearray(pin)
    if missing:
        a, b = missing
        expected[a:b] = bytes([8])*(b-a)
    mask = bytes(i & ~64 for i in range(256))
    assert other.translate(mask) == expected
    assert mid[delta:-3].translate(mask) == expected[delta:-3]
    tx = ho.translate(bytes(i >> 4 & 3 for i in range(256)))
    outgoing = []
    for row in rows:
        if "tx" in row:
            a, b = row["tx"]
            raw = network(tx, a, b, bytes.fromhex(row["response"]["value"]))
            assert raw.startswith("0200000000020200000000010800")
            outgoing.append(raw)
            row["tx"] = [a+boot_end, b+boot_end]
    assert len(outgoing) == 2
    for p in packets:
        for field in ("start", "end", "k"):
            p[field] += boot_end
    if packets_out is not None:
        packets_out.extend(turns)
        packets_out.extend(packets)
    instruction_words = sum(k == 2 and device[16*(dbase+boot_end+i)+5] == 0x10
                            for i, k in enumerate(handoff))
    return dict(quick=quick, clock_hz=48_000_000, duration=stop, host_sha256=digest(host),
                device_sha256=digest(device), boot=control, status_end=turns[-1]["end"],
                pages_sha256=staged, switch=boot_end, armed=arm, switch_reads=handoff.count(12),
                switch_writes=handoff.count(2), instruction_words=instruction_words,
                idle_before_sof=first-arm, reports=reports,
                packet_count=len(turns)+len(packets), inputs=incoming, polls=rows,
                masked=[x+boot_end for x in missing] if missing else None, forwarded=outgoing)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("host", type=Path)
    parser.add_argument("device", type=Path)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--no-loss", action="store_true")
    args = parser.parse_args()
    print(json.dumps(inspect(read(args.host), read(args.device), quick=args.quick, lose=not args.no_loss),
                     indent=2))
