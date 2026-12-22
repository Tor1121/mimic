# SPDX-License-Identifier: Apache-2.0
"""Independent checks on fixed-format IPv4 and UDP packet controls."""
from binascii import crc32
from struct import unpack

from eth_10base_t import frame
from filtered import PREFIX
from retry_trial import RetryTrial
from reverse_trial import DEFAULT, ReverseTrial


def checksum(data):
    """RFC 1071, network-order pairs, even byte count here."""
    total = sum(unpack("!%dH" % (len(data)//2), data))
    while total > 65535:
        total = (total & 65535) + (total >> 16)
    return total ^ 65535


def pseudo(body):
    return body[26:34] + b"\x00\x11" + body[38:40] + body[34:]


def validate(body):
    assert len(body) == 14 + int.from_bytes(body[16:18], "big")
    assert len(body) == 34 + int.from_bytes(body[38:40], "big")
    assert checksum(body[14:34]) == checksum(pseudo(body)) == 0
    assert body[40:42] != bytes(2)


def baseline(format):
    trial = ReverseTrial(format=format)
    body = trial.raw[:-4]
    validate(body)
    assert body[:-16] == PREFIX[format]
    return body


def reject(body, **kwargs):
    # Always replace the Ethernet FCS after damage. These tests must
    # pass even when an Ethernet MAC alone would accept the packet.
    raw = frame(body)
    assert crc32(raw) == 0x2144df1c
    return ReverseTrial(raw=raw, mode="payload", **kwargs)


def changed(body, index, mask=1):
    return body[:index] + bytes([body[index] ^ mask]) + body[index+1:]


def retarget(body, index):
    other = bytearray(changed(body, index))
    other[24:26] = other[40:42] = bytes(2)
    other[24:26] = checksum(other[14:34]).to_bytes(2, "big")
    other[40:42] = (checksum(pseudo(other)) or 65535).to_bytes(2, "big")
    return bytes(other)


def unrelated(body):
    yield changed(body, 0)               # other MAC, IP and UDP untouched
    for index in (19, 29, 36):           # IP ID, source address, destination port
        yield retarget(body, index)
    # Swap only the two 16-bit halves of the first mirror. The UDP
    # checksum is unchanged, but it no longer complements the report.
    swapped = body[:-12] + body[-10:-8] + body[-12:-10] + body[-8:]
    assert swapped != body
    yield swapped


def group(format, first=DEFAULT):
    yield RetryTrial(first, ("missing", "pid"), format=format, distract=True)
    for body in unrelated(baseline(format)):
        validate(body)
        yield reject(body, toggle=1)
    yield RetryTrial(b"\xff"*8, ("late", "late_j"), toggle=1, format=format, distract=True)
    yield ReverseTrial(bytes(8), format=format)
