# SPDX-License-Identifier: Apache-2.0
"""A fixed UDP flow, exact prefix and complements on chip, with ACK recovery."""
from copy import deepcopy
from pathlib import Path

from mimic import isa
from mimic.asm import assemble
from reverse_stream import MORE
from retry import Retrying, images


# Constant header, including IP and UDP checksums. The sixteen live
# bytes are two 32-bit values each followed by its one's complement.
# Every valid pair contributes a fixed sum to the UDP checksum.
MAC = bytes.fromhex("020000000002 020000000001 0800")
PREFIX = {
    "udp": MAC + bytes.fromhex("4500002e000040004011b6bbc0000201c0000202 b798bb80001a07950108"),
    "udp_repeat": MAC + bytes.fromhex("45000036000040004011b6b3c0000201c0000202 "
                                      "b798bb8000221ef00108 4d494d4943010b01"),
}
PROGS = assemble(Path(__file__).with_suffix(".pio").read_text())


def expected(word, successor):
    """Make an SM1 page comparing exactly this little-endian word."""
    p = deepcopy(PROGS["compare_word"])
    low = (word >> 1 & 1) | ((word & 1) << 1)
    values = [low] + [(word >> (2+5*i)) & 31 for i in range(6)]
    for i, value in enumerate(values):
        assert p.instructions[2*i] == isa.encode_set(isa.SET_X, 0)
        p.instructions[2*i] = isa.encode_set(isa.SET_X, value)
    for label in ("pass_word", "fail_word"):
        p.instructions[p.public[label]] = isa.encode_set(isa.SET_PINS, successor)
    return p


def filtered_pages(format="udp_repeat"):
    if format not in PREFIX:
        raise ValueError("expected udp or udp_repeat")
    prefix = PREFIX[format]
    count = len(prefix)//4
    pages = images()
    rx = pages[0] = deepcopy(PROGS["inspect"])
    rx.instructions[rx.public["header"]] = isa.encode_set(isa.SET_Y, count, 18)
    pages[5] = PROGS["verify"]
    # IRQ1 carries the PID. Either successful ACK uses the same receiver.
    route = pages[8] = deepcopy(pages[8])
    first = route.instructions.index(isa.encode_set(isa.SET_PINS, 5))
    route.instructions[first] = isa.encode_set(isa.SET_PINS, 0)
    pages[4] = PROGS["checked_ack"]
    for i in range(count):
        word = int.from_bytes(prefix[4*i:4*i+4], "little")
        pages[9+i] = expected(word, 10+i if i+1 < count else 22)
    pages[23] = PROGS["compare_pair"]
    pair = pages[22] = deepcopy(pages[23])
    offset = pair.public["done"]
    pair.instructions[offset:] = [isa.encode_set(isa.SET_X, 0), isa.encode_set(isa.SET_PINS, 23)]
    assert len(pair.instructions) == 32
    return pages


class Filtered(Retrying):
    """Accept a single configured Ethernet/IPv4/UDP format only.

    The entire prefix, both complemented words, exact frame length
    and FCS must match. Both the MAC addresses and the UDP ports
    are fixed. Load on a fresh chip. Read status only in a quiet gap.
    """
    def __init__(self, host, address=44, endpoint=1, format="udp_repeat"):
        pages = filtered_pages(format)
        self.install(host, address, endpoint, pages[0], pages, sender=MORE["gated"],
                     encoder=pages[9])
