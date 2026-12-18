"""Non-blind second attempt. Convert scale counts to the judge's format."""
from mimic.host import SMConfig


def encode(counts, inches):
    # Round 1/20480 inch to 0.0005 inch or 0.01 mm, ties away from zero.
    units = 2000 if inches else 2540
    magnitude = (abs(counts) * units + 10240) // 20480
    if magnitude > 0xffff:
        raise ValueError("reading exceeds 16 bits")
    sign = 1 << 20 if counts < 0 and magnitude else 0
    unit = 1 << 23 if inches else 0
    return magnitude | sign | unit


def send(host, program, pair, inches=False):
    """From reset, drive CLK on 0 and DATA on 1 at a 40 MHz chip clock."""
    words = [encode(counts, inches) for counts in pair]
    host.load_program(program, 0)
    cfg = SMConfig.for_program(program).set_clkdiv(40_000_000 / 720_000)
    cfg.set_out_pins(1, 1).set_set_pins(1, 1).set_sideset_pins(0)
    cfg.set_out_shift(True, False, 24)
    host.sm_init(0, cfg)
    host.sm_set_pindirs(0, 3, 3)
    for word in words:
        host.put(0, word)
    host.set_enabled(1)
