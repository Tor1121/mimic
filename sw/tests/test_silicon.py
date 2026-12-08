"""What a real RP2040 did, replayed on the model.

verif/silicon/pio_in_stall.py was run on a Raspberry Pi Pico W (RP2040,
MicroPython) on 2026-12-07 by the project's owner. It asks what happens to
an IN with autopush that finds the RX FIFO full while the pin it reads
changes. The lists below are what the Pico printed: GPIO 15 as it appears
in each of six words. The model has to give the same six words for the same
programs.

(Before that run the model kept the level from when the IN first ran, as
the emulator it is compared with does. The fifth word shows that the real
chip does not.)
"""
import pytest

from mimic import regs as R
from util import Bench, start

WHOLE_WORD = """
    .program whole_word
    .wrap_target
        in pins, 32
    .wrap
"""
LAST_BYTE = """
    .program last_byte
    .wrap_target
        in null, 24
        in pins, 8
    .wrap
"""
PIN = 15

# (program, level while the FIFO fills, level while the fifth IN waits): the six words on the Pico
MEASURED = {
    ("whole_word", 1, 0): [0x00000001] * 4 + [0x00000000] * 2,
    ("whole_word", 0, 1): [0x00000000] * 4 + [0x00000001] * 2,
    ("last_byte", 0, 1): [0x00000000] * 4 + [0x00000001] * 2,
    ("last_byte", 1, 0): [0x00000001] * 4 + [0x00000000] * 2,
}


@pytest.mark.parametrize("name,first,then", list(MEASURED))
@pytest.mark.parametrize("div", [1, 24])       # the Pico's machine ran at 1 MHz; the rule is not about speed
def test_an_in_that_waits_for_room_is_as_on_an_rp2040(name, first, then, div):
    b = Bench()
    b.pads_in = first << PIN
    start(b, {"whole_word": WHOLE_WORD, "last_byte": LAST_BYTE}[name],
          in_shift=(False, True, 32), in_pins=(PIN,), clkdiv_int_frac=(div,))
    b.run(40 * div)                             # four words pushed; the fifth IN is waiting
    assert b.host.rx_level(0) == 4
    b.pads_in = then << PIN
    b.run(40 * div)
    words = []
    for _ in range(6):
        words.append(b.host.get_blocking(0))
        b.run(8 * div)
    assert words == MEASURED[(name, first, then)]
