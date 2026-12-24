# SPDX-License-Identifier: Apache-2.0
"""Changing datagrams, both end-around carries, correct-FCS negative controls."""
import json
from random import Random

from check_retry import exercise
from checked_udp import CheckedUDP
from eth_10base_t import frame
from filtered_trial import changed, checksum, pseudo, retarget, validate
from udp_trial import CAPTURE, REPORT, datagram, packet_group, receive, rejected


def test_kernel_reply():
    result = exercise(CheckedUDP, packet_group(), format="linux")
    print(json.dumps(result, sort_keys=True))


def test_checksums():
    def trials():
        neutral = bytes.fromhex("d77c000000000000")
        payloads = [bytes(8), neutral, b"\xff"*8, b"\x00\xff"*4, b"\xff\x00"*4,
                    bytes(range(8)), REPORT, b"\xab"*8]
        ids = [0x0000, 0xffff, 0xb6bb, 0xb6bc, 0xb6ba, 0x94ba, 0xb2a3, 0x0100]
        rng = Random(735)
        for i in range(24):
            report = payloads[i] if i < len(payloads) else rng.randbytes(8)
            ident = ids[i] if i < len(ids) else rng.randrange(65536)
            body = datagram(report, ident)
            if report == neutral:
                assert body[40:42] == b"\xff\xff"
            if ident == 0xb6bb:
                assert body[24:26] == bytes(2)
            yield receive(frame(body), toggle=i%2, phase=i, ppm=100*(-1)**i,
                          usb_ppm=(500, 0, -500)[i//8], usb_jitter=0.1,
                          usb_phase=(i-11.5)/24, ack_gap=1+i%6)

    result = exercise(CheckedUDP, trials(), format="linux")
    published = [n - result["clocks"]//24 * i for i, (n, _, _) in enumerate(result["publish"])]
    assert len(published) == 24
    print("Unmirrored UDP publication range", min(published), max(published))


def test_reject_and_rearm():
    def trials():
        base = CAPTURE[:-4]
        yield receive(CAPTURE)
        for index in (18, 19, 24, 25):
            body = changed(base, index)
            assert checksum(body[14:34]) and not checksum(pseudo(body))
            yield rejected(body, 1)
        for index in (40, 41, *range(52, 60)):
            body = changed(base, index)
            assert checksum(pseudo(body)) and not checksum(body[14:34])
            yield rejected(body, 1)
        # The disabled checksum must fail even if the arithmetic adds to zero.
        neutral = datagram(bytes.fromhex("d77c000000000000"), 0xfef0)
        disabled = neutral[:40] + bytes(2) + neutral[42:]
        assert checksum(pseudo(disabled)) == 0
        yield rejected(disabled, 1)
        for body in (changed(base, 5), retarget(base, 29), retarget(base, 21),
                     datagram(REPORT, 1, dest=47001),
                     datagram(REPORT, 2, marker=b"MIMIC-TX\x01\x08")):
            validate(body)
            yield rejected(body, 1)
        for length in (3, 18, 27, 40, 44, 51, 54, 58, 59):
            yield rejected(base[:length], 1)
        yield rejected(base + bytes(1), 1)
        yield receive(changed(CAPTURE, 63), 1, good=False)
        yield receive(frame(datagram(bytes(8), 0xffff)), 1)

    result = exercise(CheckedUDP, trials(), format="linux")
    assert len(result["publish"]) == 2 and result["status"]["bad_frame_seen"]


def test_rotations():
    """Arithmetic check, separate from the program and replay checks."""
    # Fixed parts with the live field zeroed. Include the UDP length
    # once in the pseudo-header and once in the datagram itself.
    fixed = datagram(bytes(8), 0)
    ip = fixed[14:24] + bytes(2) + fixed[26:34]
    udp = pseudo(fixed[:40] + bytes(2) + fixed[42:])
    assert (checksum(ip), checksum(udp)) == (0xb6bb, 0xd77c)
    for header, width in ((ip, 4), (udp, 8)):
        start = int.from_bytes(checksum(header).to_bytes(2, "big"), "little")
        for word in range(65536):
            raw = word.to_bytes(2, "big")
            serial = int.from_bytes(raw, "little")
            y = start
            for _ in range(16//width):
                y -= serial & ((1 << width) - 1)
                if y < 0:
                    y += 65535
                y = ((y | y << 16) >> width) & 65535
                serial >>= width
            assert y.to_bytes(2, "little") == checksum(header+raw).to_bytes(2, "big")


def test_longest_loop():
    bound = 5*255
    pairs = [(high, (0xd77c - 256*high) % 65535) for high in range(bound+1)]
    possible = [(h, l) for h, l in pairs if l <= bound]
    assert len(possible) == 25
    maximum = max(h+l for h, l in possible)
    assert maximum == 2379
    body = datagram(b"\xff"*8, 0xffff)
    assert sum(body[40:42]+body[52:]) == maximum
