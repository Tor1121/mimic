# SPDX-License-Identifier: Apache-2.0
"""Unmirrored application datagrams and their independently built corruptions."""
from binascii import crc32
from struct import pack

from eth_10base_t import frame
from filtered_trial import changed, checksum, pseudo, validate
from retry_trial import RetryTrial
from reverse_trial import ReverseTrial


# A kernel reply observed over a private link, including its Ethernet FCS.
CAPTURE = bytes.fromhex("02000000000102000000000208004500002e6ce74000401149d4c0000202c0000201"
                        "bb80b798001acb6a4d494d49432d52580108f56434d729f1b7e4adc59f70")
REPORT = CAPTURE[-12:-4]
WAIT = 12000


def datagram(report, ident, *, marker=b"MIMIC-RX\x01\x08", dest=47000):
    """Construct independently of any program constants or instruction images."""
    assert len(report) == 8 and len(marker) == 10
    mac = bytes.fromhex("020000000001 020000000002 0800")
    addr = bytes([192, 0, 2, 2, 192, 0, 2, 1])
    ip = pack("!BBHHHBBH", 0x45, 0, 46, ident, 0x4000, 64, 17, 0) + addr
    ip = ip[:10] + pack("!H", checksum(ip)) + addr
    data = marker + report
    udp = pack("!HHHH", 48000, dest, 26, 0)
    check = checksum(addr + pack("!HH", 17, 26) + udp + data)
    body = mac + ip + udp[:6] + pack("!H", check or 65535) + data
    validate(body)
    return body


def receive(raw, toggle=0, good=True, **kw):
    return ReverseTrial(raw[52:60] if good else REPORT, raw=raw, toggle=toggle,
                        mode="good" if good else "payload", wait_for_report=WAIT, **kw)


def rejected(body, toggle=0):
    raw = frame(body)
    assert crc32(raw) == 0x2144df1c
    return receive(raw, toggle, good=False)


def packet_group(report=REPORT, second=b"\xff"*8):
    """One missed ACK, a corrupted UDP payload with a correct FCS and a new ID."""
    first = frame(datagram(report, 0x6ce7))
    if report == REPORT:
        assert first == CAPTURE
    other = frame(datagram(bytes(x ^ 255 for x in report), 0x94ba))
    yield RetryTrial(report, ("missing",), raw=first, wait_for_report=WAIT,
                     distract=True, distractor_raw=other)
    wrong = changed(other[:-4], 53)
    assert checksum(pseudo(wrong))
    yield rejected(wrong, toggle=1)
    yield receive(frame(datagram(second, 0xffff)), toggle=1, ppm=-100, phase=23)
