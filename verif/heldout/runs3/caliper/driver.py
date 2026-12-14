"""Emulate the two-word scale output described in Chinese Scales."""
from mimic.host import SMConfig


COUNTS_PER_INCH = 20480


def _pair(absolute, relative):
    if not all(isinstance(v, int) and -(1 << 23) <= v < (1 << 23)
               for v in (absolute, relative)):
        raise ValueError("positions must be signed 24-bit counts")
    return absolute & 0xffffff, relative & 0xffffff


class Caliper:
    """Start continuous readings. Both positions are in 1/20480 inch counts."""

    def __init__(self, host, sm, prog, data, clock, absolute, relative,
                 fast=False, clk_hz=40_000_000):
        first = _pair(absolute, relative)
        if data == clock or not all(0 <= p <= 7 for p in (data, clock)):
            raise ValueError("choose distinct bidirectional pads 0..7")
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        cfg = SMConfig.for_program(prog)
        cfg.set_out_pins(data, 1).set_set_pins(data, 1).set_sideset_pins(clock)
        cfg.set_out_shift(True, False, 24).set_mov_status(False, 2)
        cfg.set_fifo_join("tx").set_clkdiv(clk_hz / 720_000)
        host.sm_init(sm, cfg)
        both = (1 << data) | (1 << clock)
        host.sm_set_pins(sm, 0, both)
        host.sm_set_pindirs(sm, both, both)
        # 536 ticks from first rise to idle, 24 more outside the idle loop.
        ticks = 14_400 if fast else 216_000
        host.put(sm, (ticks - 560) // 16 - 1)
        for word in first:
            host.put(sm, word)
        host.set_enabled(1 << sm)

    def queue(self, absolute, relative):
        """Queue one reading. If full, leave the queue untouched."""
        pair = _pair(absolute, relative)
        if self.host.tx_level(self.sm) > 6:
            raise BufferError("no room for a pair")
        for word in pair:
            self.host.put(self.sm, word)


class Readout:
    """Passive receiver. Connect DATA and CLK to consecutive input pads."""

    def __init__(self, host, sm, prog, data, clk_hz=40_000_000):
        if not 0 <= data <= 6:
            raise ValueError("choose neighbouring pads in 0..7")
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        cfg = SMConfig.for_program(prog)
        cfg.set_in_pins(data).set_jmp_pin(data)
        cfg.set_in_shift(True, False, 32).set_out_shift(True, False, 32)
        cfg.set_fifo_join("rx").set_mov_status(True, 7)
        cfg.set_clkdiv(clk_hz / 2_000_000).set_watchdog(prog.public["armed"], 8)
        host.sm_init(sm, cfg)
        host.sm_set_pindirs(sm, 0, 3 << data)
        host.set_enabled(1 << sm)

    def read(self):
        """Return an (absolute, relative) pair or None. Capacity is four pairs."""
        if self.host.rx_level(self.sm) < 2:
            return None
        relative = _signed(self.host.get(self.sm))
        absolute = _signed(self.host.get(self.sm))
        return absolute, relative


def _signed(word):
    value = word >> 8
    return value - (1 << 24) if value & (1 << 23) else value
