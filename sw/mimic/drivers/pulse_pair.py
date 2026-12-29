"""Common timing for the chosen PPM sum and SENT profiles."""
from ..host import SMConfig


class PulseTx:
    def __init__(self, host, sm, prog, pin, clk_hz=40e6):
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_clkdiv(clk_hz / 1e6)
        c.set_set_pins(pin, 1).set_out_shift(True, False, 32)
        c.set_fifo_join("tx")
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 1 << pin, 1 << pin)
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        host.set_enabled(1 << sm)

    def pulse(self, low, period):
        if not isinstance(low, int) or not 2 <= low <= 65537:
            raise ValueError("pulse low time must be 2..65537 ticks")
        if not isinstance(period, int) or not 5 <= period - low <= 65540:
            raise ValueError("pulse period minus low time must be 5..65540 ticks")
        self.host.put_blocking(self.sm, (low - 2) | ((period - low - 5) << 16))


class PeriodRx:
    def __init__(self, host, sm, prog, pin, clk_hz=40e6):
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_clkdiv(clk_hz / 2e6)
        c.set_in_pins(pin).set_jmp_pin(pin)
        c.set_fifo_join("rx")
        host.sm_init(sm, c)
        host.set_enabled(1 << sm)

    def period(self):
        return self.host.get_blocking(self.sm) + 3
