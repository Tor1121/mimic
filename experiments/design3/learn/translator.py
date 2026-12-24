# SPDX-License-Identifier: Apache-2.0
"""A reprogrammable four-bit translator. The loader never sees the table."""
from pathlib import Path

from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

HERE = Path(__file__).resolve().parent
IMAGES = assemble((HERE / "teach.pio").read_text())
COMMIT = 1 << 14
STROBE = 1 << 15
IDLE = 1 << 8  # /CS high
REARM = 1


def replies():
    words = list(IMAGES["translate"].instructions)
    assert len(words) == 4 and words[2:] == [0xe000, 0xa0a0]
    return words[:2] + words[2:]*15


def enable_pages(c):
    return c._field("extctrl", R.EXTCTRL_PAGES_LSB, 1, 1)


def install(h, fair=True, workers=True):
    if fair:
        h.page_fair()
    h.store_write(0, replies())
    h.store_page(1, IMAGES["traffic"])
    h.store_page(2, IMAGES["teach"])
    for i in (0, 1):
        c = enable_pages(SMConfig()).set_set_pins(27, 5).set_out_pins(10, 1)
        h.load_program(IMAGES["traffic"], i)
        h.sm_init(i, c)
    for i in (2, 3):
        c = enable_pages(SMConfig.for_program(IMAGES["teach"]))
        c.set_wrap(3, 0).set_sideset_pins(27).set_jmp_pin(14)
        c.set_out_pins(8+i-2, 1).set_set_pins(12, 4).set_in_pins(0)
        c.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
        h.load_program(IMAGES["teach"], i)
        h.sm_init(i, c)
        h.sm_exec(i, isa.encode_set(isa.SET_X, i-2))
    h.look_up(2, writes=True)
    h.enable_in_sync(15 if workers else 12)
