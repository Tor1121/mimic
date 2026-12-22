"""Xiaomi on a fresh Mimic. The optional receiver takes a demodulated signal."""
from mimic.host import SMConfig

ENVELOPE, CARRIER, DONE = 12, 13, 14


def checksum(d, f):
    return (d ^ (d >> 4) ^ f ^ (f >> 4)) & 15


def press_word(d, f):
    if not (0 <= d <= 255 and 0 <= f <= 255):
        raise ValueError("D and F must be bytes")
    frame = d << 12 | f << 4 | checksum(d, f)
    # 10 us ticks. Ten dibits, each with a 58-tick mark and (2+s) units low.
    units = sum((frame >> shift) & 3 for shift in range(0, 20, 2))
    gap = 3000 - (100 + 58 + 10 * 116 + 29 * units + 58)
    # !OSRE, OUT, X+1 jumps, Y-- and reload (or NOP).
    return frame << 12 | (gap - 5)


def setup_tx(host, programs, clock):
    tx = programs["xiaomi_tx"]
    cfg = SMConfig.for_program(tx)
    cfg.set_clkdiv(clock / 100_000).set_out_shift(False, False, 20)
    cfg.set_in_shift(False, False, 32)
    cfg.set_sideset_pins(ENVELOPE).set_set_pins(DONE, 1)
    host.load_program(tx, 0)
    host.sm_init(0, cfg)

    carrier = programs["xiaomi_carrier"]
    cfg = SMConfig.for_program(carrier)
    cfg.set_clkdiv(clock / (36_000 * 32)).set_set_pins(CARRIER, 1)
    host.load_program(carrier, 1)
    host.sm_init(1, cfg)


def setup_rx(host, programs, clock, pin=ENVELOPE):
    rx = programs["xiaomi_rx"]
    cfg = SMConfig.for_program(rx)
    cfg.set_clkdiv(clock / 100_000).set_in_shift(False, False, 32)
    cfg.set_in_pins(pin).set_jmp_pin(pin)
    host.load_program(rx, 2)
    host.sm_init(2, cfg)


def read_frame(host):
    word = host.get(2)
    d, f = word >> 12, (word >> 4) & 255
    if checksum(d, f) != word & 15:
        raise ValueError("bad Xiaomi check nibble")
    return d, f
