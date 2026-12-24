# SPDX-License-Identifier: Apache-2.0
"""Four programs, one display. A request pin asks for one of two warning pages."""
from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

IMAGES = assemble(Path(__file__).with_name("alarm.pio").read_text())


def pages(c):
    return c.set_wrap(0, 31).set_set_pins(27, 5)._field("extctrl", R.EXTCTRL_PAGES_LSB, 1, 1)


def install(h, fair, layers):
    h.pio_compat(outputs=layers)
    h.page_fair(fair)
    for i, name in enumerate(("arm", "first", "second", "pulse")):
        h.store_page(i, IMAGES[name])
    for i in (0, 1):
        h.load_program(IMAGES["pulse"], i)
        h.sm_init(i, pages(SMConfig()).set_out_pins(12+i, 1))
    h.load_program(IMAGES["mirror"], 2)
    h.sm_init(2, SMConfig.for_program(IMAGES["mirror"]).set_out_pins(8, 4).set_in_pins(1))
    h.load_program(IMAGES["arm"], 3)
    c = pages(SMConfig.for_program(IMAGES["arm"]))
    c.set_out_pins(8, 4).set_jmp_pin(5).set_sideset_pins(14)
    c.set_out_shift(True, False, 32).set_out_special(True, True, 4)
    h.sm_init(3, c)
    h.enable_in_sync(15)


def pins(t):
    value = 1 + (t*5 % 14)
    return (value << 1) | int(42 <= t < 657 or 1287 <= t < 1993) | (int(t >= 1200) << 5)
