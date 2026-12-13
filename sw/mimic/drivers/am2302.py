"""Emulate a polled AM2302 sensor with sw/examples/am2302.pio.

    sensor = Am2302(host, sm, progs["am2302"], pin, clk_hz)
    sensor.queue(652, -101)     # 65.2% RH, -10.1 degrees C
"""
from ..host import SMConfig


class Am2302:
    """Queue one measurement before each request. The controller provides
    the start pulse and spaces requests more than two seconds apart."""

    def __init__(self, host, sm, prog, pin, clk_hz):
        if not 0 <= pin < 8:
            raise ValueError("use a bidirectional pad with a pull-up")
        self.host, self.sm = host, sm
        c = SMConfig.for_program(prog)
        c.set_in_pins(pin).set_jmp_pin(pin).set_set_pins(pin, 1)
        c.set_out_shift(False, False, 32).set_clkdiv(clk_hz / 1_000_000)
        host.load_program(prog, sm)
        host.sm_init(sm, c)
        host.sm_set_pindirs(sm, 0, 1 << pin)
        host.sm_set_pins(sm, 0, 1 << pin)
        host.set_enabled(1 << sm)

    def queue(self, humidity, temperature):
        """Integer tenths of percent RH and tenths of a degree Celsius."""
        if not 0 <= humidity <= 1000 or not -400 <= temperature <= 800:
            raise ValueError("reading outside the AM2302 range")
        temp = abs(temperature) | (0x8000 if temperature < 0 else 0)
        check = ((humidity >> 8) + humidity + (temp >> 8) + temp) & 0xFF
        tail = ((humidity & 255) << 24) | (temp << 8) | check
        self.host.put_blocking(self.sm, tail)
        self.host.put_blocking(self.sm, (39 << 8) | (humidity >> 8))
