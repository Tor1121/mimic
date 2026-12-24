# SPDX-License-Identifier: Apache-2.0
"""Validate an unmirrored IPv4/UDP reply with changing ID and report bytes."""
from pathlib import Path

from filtered import expected, filtered_pages
from mimic import isa
from mimic.asm import assemble
from mimic.program import Program
from retry import Retrying
from reverse_stream import MORE


# Receiver's fixed flow. The zeroed fields are the changing ID and
# checksums. The final eight payload bytes are absent at configuration.
HEADER = bytes.fromhex("020000000001 020000000002 0800 "
                       "4500002e 0000 4000 4011 0000 c0000202 c0000201 "
                       "bb80b798 001a 0000") + b"MIMIC-RX\x01\x08"
PARTS = assemble(Path(__file__).with_suffix(".pio").read_text())


def residual(data):
    """One's complement of the fixed fields, byte swapped for the loop."""
    total = sum(int.from_bytes(data[n:n+2], "big") for n in range(0, len(data), 2))
    while total > 65535:
        total = (total & 65535) + (total >> 16)
    return int.from_bytes((total ^ 65535).to_bytes(2, "big"), "little")


def seed(value):
    code = PARTS["constant16"].instructions.copy()
    for i, x in enumerate([value & 1] + [(value >> (1+5*j)) & 31 for j in range(3)]):
        code[2*i] = isa.encode_set(isa.SET_X, x)
    return code


def sub(width=8, *, last=False):
    """On a word boundary two saves can be omitted before the next PULL."""
    p = PARTS["subtract"]
    code = p.instructions.copy()
    code[p.public["width"]] = isa.encode_out(isa.OUT_X, width)
    code[p.public["rotate"]] = isa.encode_in(isa.SRC_NULL, width)
    if last:
        del code[p.public["restore_bits"]]
        del code[p.public["save_bits"]]
    return code


def build(index, *parts):
    """Concatenate only self-contained fragments, relocating each local JMP."""
    words = []
    for part in parts:
        chunk = PARTS[part].instructions if isinstance(part, str) else part
        base = len(words)
        for insn in chunk:
            if insn >> 13 == isa.OP_JMP:
                assert (insn & 31) < len(chunk)
                insn += base
            words.append(insn)
    words.append(isa.encode_set(isa.SET_PINS, index+1))
    assert len(words) <= 32, (index, len(words))
    return Program(f"verify_{index}", words, wrap=len(words)-1)


def pages():
    programs = {i: pg for i, pg in filtered_pages().items() if i < 9}
    programs[0] = PARTS["capture_reply"]
    programs[5] = PARTS["reply_verdict"]
    # The first four 32-bit words and words 7..9 are constant.
    for page, word in ((9, 0), (10, 1), (11, 2), (12, 3), (18, 7), (19, 8), (20, 9),
                       (16, 5), (24, 11), (25, 12)):
        value = int.from_bytes(HEADER[4*word:4*word+4], "little")
        compare = expected(value, page+1)
        if page in (16, 24, 25):
            # Keep Y through comparisons in the middle of a running sum.
            programs[page] = build(page, compare.instructions[:14], "get_word", "hold_sum")
        else:
            programs[page] = compare
    ip = residual(HEADER[14:34])
    programs[13] = build(13, seed(ip), "get_word", "ip_size")
    programs[14] = build(14, sub(4), sub(4))
    programs[15] = build(15, sub(4), sub(4))
    programs[17] = build(17, "get_word", "ip_result")

    # Add the IPv4 pseudo-header, UDP header and all fixed application
    # bytes. Subtract the received UDP checksum and every live byte.
    udp = residual(HEADER[26:34] + b"\x00\x11\x00\x1a" + HEADER[34:])
    programs[21] = build(21, seed(udp), "get_word", "require_checksum")
    programs[22] = build(22, sub(), sub())
    programs[23] = build(23, "marker")
    programs[26] = build(26, "get_word", sub())
    for i in (27, 29, 30):
        programs[i] = build(i, sub(), sub())
    programs[28] = build(28, sub(last=True), "get_word")
    programs[31] = PARTS["udp_result"]
    assert set(programs) == set(range(32))
    return programs


class CheckedUDP(Retrying):
    """One unmirrored, verified UDP report at a time. Start in DATA0.

    Both IP identification and the last eight UDP bytes may vary.
    UDP checksum zero is rejected, even for a matching datagram.
    Do not supply another frame until the previous exchange completes.
    """
    def __init__(self, host, address=44, endpoint=1, format="linux"):
        if format != "linux":
            raise ValueError("expected the application reply format")
        image = pages()
        self.install(host, address, endpoint, image[0], image, sender=MORE["gated"],
                     encoder=image[9])
