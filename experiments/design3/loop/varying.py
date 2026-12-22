# SPDX-License-Identifier: Apache-2.0
"""Allow any IPv4 identification, checking the checksum on the chip."""
from pathlib import Path

from mimic import isa
from mimic.asm import assemble
from mimic.program import Program

from single import REPLY, compare

HERE = Path(__file__).resolve().parent
PARTS = assemble((HERE.parent / "overlap" / "checked_udp.pio").read_text())
EXIT = assemble((HERE / "variable.pio").read_text())


def _join(name, *blocks):
    """Relocate the local jumps of each independent fragment."""
    code = []
    for part in blocks:
        base = len(code)
        for word in part:
            if word >> 13 == isa.OP_JMP:
                assert (word & 31) < len(part)
                word += base
            code.append(word)
    assert len(code) <= 32
    return Program(name, code, wrap=len(code)-1)


def _seed():
    # The configured zero ID has a checksum that already includes all
    # the constant fields. Work in the order the wire bytes arrive.
    initial = int.from_bytes(REPLY[24:26], "little")
    code = list(PARTS["constant16"].instructions)
    for i, value in enumerate([initial & 1] + [(initial >> (1+5*n)) & 31 for n in range(3)]):
        assert code[2*i] == isa.encode_set(isa.SET_X, 0)
        code[2*i] = isa.encode_set(isa.SET_X, value)
    return code


def _byte(destination):
    p = PARTS["subtract"]
    nibble = list(p.instructions)
    nibble[p.public["width"]] = isa.encode_out(isa.OUT_X, 4)
    nibble[p.public["rotate"]] = isa.encode_in(isa.SRC_NULL, 4)
    return _join("two_nibbles", nibble, nibble, [isa.encode_set(isa.SET_PINS, destination)])


def install(image):
    """Add two pages for the nibbles and change the three IPv4 comparisons."""
    assert not ({6, 7} & image.keys())
    image[14] = _join("receive_identification", _seed(), EXIT["take_id"].instructions)
    image[6] = _byte(7)
    image[7] = _byte(15)
    fixed = compare(15, int.from_bytes(REPLY[20:24], "little"))
    image[15] = _join("check_flags", fixed.instructions[:14], EXIT["check_flags"].instructions)
    image[16] = EXIT["check_sum"]
    assert len(image) == 23
