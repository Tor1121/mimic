"""Alternate formats for two of the third round's programs.

Use the programs in examples/readouts.pio. The original programs and
measurements remain in verif/heldout/runs3.
"""
from ..host import SMConfig


def start_display(host, sm, program, common_anode=False, open_nine=False):
    """BCD on 11..14, point on 15, segments a..g and point on 0..7.
    Reserve LOOK and store words 0..31. Codes 10..15 blank the digit.
    """
    off = 255 if common_anode else 0
    glyphs = [0x3f, 6, 0x5b, 0x4f, 0x66, 0x6d, 0x7d, 7, 0x7f, 0x67 if open_nine else 0x6f] + [0] * 6
    host.store_write(0, [(glyph | dp) ^ off for dp in (0, 128) for glyph in glyphs])
    host.load_program(program, sm)
    cfg = SMConfig.for_program(program)
    cfg.set_in_pins(11).set_in_shift(False, True, 5)
    cfg.set_out_pins(0, 8).set_out_shift(True, False, 32).set_clkdiv(1)
    host.sm_init(sm, cfg)
    host.sm_set_pins(sm, off, 255)
    host.sm_set_pindirs(sm, 255, 255)
    host.look_up(sm)
    host.set_enabled(1 << sm)


def caliper_word(counts, inches=False):
    """Convert a signed 1/20480 inch position for the sign-magnitude
    variant. Resolution 0.01 mm or 0.0005 inch. Nearest, ties away from
    zero. Do not feed these words to a two's-complement readout.
    """
    if not isinstance(counts, int):
        raise ValueError("integer scale counts required")
    magnitude = (abs(counts) * (2000 if inches else 2540) + 10240) // 20480
    if magnitude > 0xffff:
        raise ValueError("position exceeds the 16-bit magnitude")
    sign = 1 << 20 if counts < 0 and magnitude else 0
    raw = magnitude | sign | (int(inches) << 23)
    return raw


class CaliperTx:
    """One sign-magnitude position per word, clocked at 90 kHz. Queue
    absolute and relative separately if both positions are needed.
    """
    def __init__(self, host, sm, program, data, clock, clk_hz=40_000_000):
        if data == clock or not all(0 <= p <= 7 for p in (data, clock)):
            raise ValueError("choose two distinct bidirectional pads")
        self.host, self.sm = host, sm
        host.load_program(program, sm)
        cfg = SMConfig.for_program(program)
        cfg.set_out_pins(data, 1).set_sideset_pins(clock)
        cfg.set_out_shift(True, False, 24).set_clkdiv(clk_hz / 720_000)
        host.sm_init(sm, cfg)
        both = (1 << data) | (1 << clock)
        host.sm_set_pins(sm, 0, both)
        host.sm_set_pindirs(sm, both, both)
        host.set_enabled(1 << sm)

    def send(self, counts, inches=False):
        self.host.put_blocking(self.sm, caliper_word(counts, inches))
