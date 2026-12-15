"""Single digit BCD display driver for Mimic, with optional decimal point."""

from mimic.host import SMConfig


# "7-segment Display Truth Table", bit 0 = a through bit 6 = g.
# The tutorial's 9 has an open bottom (d off). Blank unused BCD codes.
GLYPHS = (0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x67) + (0,) * 6


def start(host, sm, prog, common_anode=False):
    """From reset, dedicate store words 0..31 and LOOK to this machine.

    Drive BCD on ui_in[6:3] (A on bit 3), point on ui_in[7] (tie low
    if unused). Read the segment levels on uio[7:0]. No host traffic
    is needed after setup. Use ordinary single-line SPI.
    """
    off = 0xFF if common_anode else 0
    table = [(glyph | point) ^ off for point in (0, 0x80) for glyph in GLYPHS]
    host.store_write(0, table)
    host.load_program(prog, sm)
    cfg = SMConfig.for_program(prog)
    cfg.set_in_pins(11).set_in_shift(False, True, 5)
    cfg.set_out_pins(0, 8).set_out_shift(True, False, 32)
    cfg.set_clkdiv(1)
    host.sm_init(sm, cfg)
    host.sm_set_pins(sm, off, 0xFF)
    host.sm_set_pindirs(sm, 0xFF, 0xFF)
    host.look_up(sm)
    host.set_enabled(1 << sm)
