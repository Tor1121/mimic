"""One Humax 4Phase press on a freshly reset Mimic, optional envelope RX."""

from mimic import regs
from mimic.host import SMConfig

ENVELOPE, CARRIER, DONE = 12, 13, 14


def frame_word(d, s, t, f):
    """MSB first, followed by the count for the 95 ms extent loop."""
    if not (0 <= d < 64 and 0 <= s < 64 and t in (0, 1) and 0 <= f < 128):
        raise ValueError("Humax field out of range")
    bits = d << 16 | s << 10 | t << 8 | f << 1 | (~f & 1)
    return bits << 10 | 561


def send(host, programs, clk_hz, fields, receive=False):
    """Preload both frames. When receiving, use internal pad loopback."""
    if clk_hz < 200_000 or clk_hz % 200_000:
        raise ValueError("need an integral number of clocks per 5 us")

    def load(sm, program, config, entry=0):
        host.load_program(program, sm)
        host.sm_init(sm, config, entry)

    tx = programs["humax_tx"]
    cfg = SMConfig.for_program(tx).set_out_shift(False, False, 22)
    load(0, tx, cfg.set_clkdiv(clk_hz // 200_000), tx.public["start"])
    clock = programs["humax_clock"]
    load(1, clock, SMConfig.for_program(clock).set_clkdiv(clk_hz / 112_000))
    gate = programs["humax_gate"]
    cfg = SMConfig.for_program(gate).set_in_pins(21).set_sideset_pins(ENVELOPE)
    load(2, gate, cfg, gate.public["sample"])

    if receive:
        host.bus.write(regs.SYSCFG, 1)
        rx = programs["humax_rx"]
        cfg = SMConfig.for_program(rx).set_in_pins(ENVELOPE)
        cfg.set_in_shift(False, True, 24).set_clkdiv(3 * (clk_hz // 200_000))
        load(3, rx, cfg)

    d, s, f = fields
    for t in (0, 1):
        host.put(0, frame_word(d, s, t, f))
    host.enable_in_sync(15 if receive else 7)


def received(host):
    """Read two frames after the press, rejecting bad symbols or checks."""
    if host.rx_level(3) != 4:
        raise ValueError("incomplete press")
    frames = []
    for t in (0, 1):
        samples = host.get(3) << 24 | host.get(3)
        if samples >> 44 != 0b1100:
            raise ValueError("bad leader")
        bits = 0
        for shift in range(40, -1, -4):
            dibit = (0b0011, 0b0001, 0b1000, 0b1100).index(samples >> shift & 15)
            bits = bits << 2 | dibit
        if (bits >> 8 & 3) != t or (bits & 3) not in (1, 2):
            raise ValueError("bad toggle or function check")
        frames.append((bits >> 16, bits >> 10 & 63, bits >> 1 & 127))
    if frames[0] != frames[1]:
        raise ValueError("fields changed during press")
    return frames[0]
