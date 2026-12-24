# SPDX-License-Identifier: Apache-2.0
"""Recover one full-speed IN and the resulting frame from three or four probes.

No sender model, expected bytes, original trace, clock number or direction signals.
All intervals in the result are half-open and index the oldest-first recording.
"""
from argparse import ArgumentParser
from binascii import crc32
import json
from pathlib import Path
from struct import unpack


def expect(good, detail):
    if not good:
        raise ValueError(detail)


def little(bits):
    return sum(b << i for i, b in enumerate(bits))


def usb_crc(bits, width):
    # Reflected USB CRC. Feed data and CRC, check the fixed remainder.
    reg = (1 << width) - 1
    tap, residue = {5: (0x14, 0x06), 16: (0xa001, 0xb001)}[width]
    for bit in bits:
        reg = (reg >> 1) ^ (tap if (reg ^ bit) & 1 else 0)
    expect(reg == residue, f"USB CRC{width}")


def packet(line, pos):
    while pos < len(line) and line[pos] == 2:
        pos += 1
    start = pos
    prev, run = 2, 0
    body = []
    while pos < len(line) and line[pos]:
        symbol = line[pos]
        expect(symbol in (1, 2) and line[pos:pos+4] == bytes([symbol])*4,
               "USB complementary levels and cell length")
        bit = int(symbol == prev)
        if run == 6:
            expect(not bit, "USB stuffing")
        else:
            body.append(bit)
        prev = symbol
        run = run + 1 if bit else 0
        pos += 4
    expect(run != 6, "USB final stuffing")
    expect(line[pos:pos+12] == bytes(8) + bytes([2])*4, "USB end")
    expect(len(body) >= 16 and little(body[:8]) == 128, "USB sync")
    pid = little(body[8:16])
    expect((pid & 15) ^ (pid >> 4) == 15, "USB PID complement")
    return pid, body[16:], (start, pos+8)


def listen_usb(line):
    token, bits, a = packet(line, 0)
    expect(token == 0x69 and len(bits) == 16, "USB IN token")
    usb_crc(bits, 5)
    address, endpoint = little(bits[:7]), little(bits[7:11])
    data, bits, b = packet(line, a[1])
    expect(data in (0xc3, 0x4b) and len(bits) == 80, "USB DATA and report length")
    usb_crc(bits, 16)
    report = little(bits[:64]).to_bytes(8, "little")
    ack, bits, c = packet(line, b[1])
    expect(ack == 0xd2 and not bits, "USB ACK")
    expect(b[0] - a[1] >= 8 and 8 <= c[0] - b[1] <= 30, "USB turn time")
    expect(all(k == 2 for k in line[c[1]:]), "USB late activity")
    return dict(address=address, endpoint=endpoint, toggle=int(data == 0x4b),
                token=a, data=b, ack=c, report=report.hex())


def ones(buf):
    return sum(unpack("!" + "H" * (len(buf)//2), buf)) % 65535 == 0


def listen_net(levels):
    # The preamble starts with a one. First high is two clocks into bit 0.
    first = levels.find(1)
    start = first - 2
    expect(start >= 0, "missing Ethernet preamble")
    # There are 72 bytes counting preamble and FCS. At 48 MHz each
    # half-bit occupies 12/5 clocks. Pick two interior samples per bit.
    count = 72 * 8
    raw = bytearray(count // 8)
    stop = start + (24*count + 2)//5
    end = start + (24*(count+3) + 2)//5
    expect(len(levels) > end, "Ethernet frame cut short")
    for i in range(count):
        left, right = (levels[start+(24*i+n)//5] for n in (6, 18))
        expect(left != right, "Ethernet missing middle transition")
        raw[i//8] |= right << (i%8)
    # Check every clock including the end pulse on TD+. The optional
    # fourth probe checks TD- separately. Inactive must resolve low.
    for t, actual in enumerate(levels[start:]):
        slot = (10*t + 5)//24
        if slot < 2*count:
            bit = (raw[slot//16] >> (slot//2 % 8)) & 1
            want = bit ^ (1 - slot%2)
        else:
            want = int(slot < 2*count + 6)
        expect(actual == want, "Ethernet half-bit width or end pulse")
    expect(raw[:8] == b"\x55" * 7 + b"\xd5", "Ethernet preamble")
    expect(crc32(raw[8:-4]) == int.from_bytes(raw[-4:], "little"), "Ethernet FCS")
    expect(raw[20:22] == b"\x08\x00", "EtherType")
    ip, udp = raw[22:42], raw[42:-4]
    expect(ip[0] == 69 and ip[9] == 17 and int.from_bytes(ip[2:4], "big") == 20 + len(udp)
           and not (int.from_bytes(ip[6:8], "big") & 0xbfff) and ones(ip), "IPv4 header")
    src, dst, size, check = unpack("!HHHH", udp[:8])
    expect(size == len(udp) and check and ones(ip[12:20] + bytes([0, 17, 0, size]) + udp),
           "UDP length or checksum")
    expect(udp[8:10] == b"\x01\x08" and all(udp[i] ^ udp[i+4] == 255
           for i in (10, 11, 12, 13, 18, 19, 20, 21)), "UDP report encoding")
    return dict(frame=(start, stop), pulse=(stop, end), ports=(src, dst), fcs=raw[-4:].hex(),
                report=(udp[10:14]+udp[18:22]).hex())


def decode(samples):
    width = {5120: 3, 4096: 4}.get(len(samples))
    expect(width and all(0 <= s < (1 << width) for s in samples), "three or four probes")
    usb = listen_usb(bytes(s & 3 for s in samples))
    if width == 4:
        pair = bytes(s >> 2 for s in samples)
        active = pair.strip(b"\x00")
        expect(active and all(x in (1, 2) for x in active), "Ethernet differential levels")
    net = listen_net(bytes(s >> 2 & 1 for s in samples))
    if width == 4:
        expect(pair.index(active) == net["frame"][0] and
               len(active) == net["pulse"][1] - net["frame"][0], "Ethernet differential interval")
    expect(usb["report"] == net["report"], "USB and UDP reports differ")
    a, b = usb["ack"]
    c, d = net["frame"]
    return dict(usb=usb, ethernet=net, simultaneous_clocks=max(0, min(b, d) - max(a, c)))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("samples", type=Path, help="5120 three-bit or 4096 four-bit samples, one byte each")
    print(json.dumps(decode(parser.parse_args().samples.read_bytes()), indent=2))
