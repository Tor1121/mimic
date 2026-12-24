# SPDX-License-Identifier: Apache-2.0
"""Route nine fixed words to SM3 and keep the variable fields on SM1."""
from pathlib import Path

from mimic import isa
from mimic.asm import assemble

from varying import EXIT, _join, _seed

PARTS = assemble(Path(__file__).with_suffix(".pio").read_text())


def install_repeated(image, holdoff=None):
    """Filter two of the eleven header words on SM1 and route the rest."""
    field = list(EXIT["take_id"].instructions)
    exit_word = isa.encode_set(isa.SET_PINS, 6)
    assert field.count(exit_word) == 1 and not image.keys() & {30, 31}
    field[field.index(exit_word)] = isa.encode_set(isa.SET_PINS, 30)
    image[17] = _join("prefix_and_id", PARTS["route_prefix"].instructions, _seed(), field)
    image[30] = PARTS["roll_id"]
    image[31] = PARTS["route_suffix"]
    # Retain the explicit side 0 on page 25 that releases the CRC unit.
    for page, old, new, side in ((25, 10, 8, 16), (29, 21, 17, 0)):
        words = image[page].instructions
        before = isa.encode_set(isa.SET_X, old, side)
        assert words.count(before) == 1
        words[words.index(before)] = isa.encode_set(isa.SET_X, new, side)
    if holdoff:
        # Page 24 reaches the FCS with X nonzero. Its JMP !X would
        # otherwise have gone back for more data. Page 26 requests
        # the delay only after JMP !X and a successful final ACK.
        fcs = image[25].instructions
        both = _join("fcs_or_holdoff", [isa.encode_jmp(isa.JMP_NOT_X, 0)],
                     fcs, holdoff.instructions)
        both.instructions[0] = isa.encode_jmp(isa.JMP_NOT_X, 1+len(fcs))
        image[25] = both
    assert set(image) == set(range(9, 32))
