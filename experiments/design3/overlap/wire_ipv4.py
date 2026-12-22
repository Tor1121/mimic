# SPDX-License-Identifier: Apache-2.0
"""Packets for digital peers, independent of the test runner and DUT checks."""
from struct import pack, unpack


def checksum(data):
    """RFC 1071, network-order pairs, pad an unpaired byte on the right."""
    if len(data) % 2:
        data = data + b"\0"
    total = sum(unpack("!%dH" % (len(data)//2), data))
    while total > 65535:
        total = (total & 65535) + (total >> 16)
    return total ^ 65535


def _seal(data, offset):
    return data[:offset] + pack("!H", checksum(data)) + data[offset+2:]


def echo(seq, length, *, reply=False):
    """Match the board ping scenario. Length includes the MACs, excludes FCS."""
    if not 60 <= length <= 1514:
        raise ValueError("Ethernet body length must be 60..1514 bytes")
    host = bytes.fromhex("3c22fb112233"), bytes([169, 254, 77, 1])
    chip = bytes.fromhex("02004d696d63"), bytes([169, 254, 77, 77])
    src, dst = (chip, host) if reply else (host, chip)
    eth = dst[0] + src[0] + b"\x08\x00"
    ip = pack("!BBHHHBBH", 0x45, 0, length-14, 7, 0x4000, 64, 1, 0) + src[1] + dst[1]
    payload = bytes((7*seq + k) & 255 for k in range(length-42))
    icmp = pack("!BBHHH", 0 if reply else 8, 0, 0, 0x1234, seq) + payload
    return eth + _seal(ip, 10) + _seal(icmp, 2)
