"""DHT11 host for dht11.pio. Use a pulled-up bidirectional pad.

Wait a second after power-up and leave more than two seconds between
requests. The sensor returns its previous measurement on each request.
"""
from ..host import SMConfig


class Dht11:
    def __init__(self, host, sm, prog, pin, clk_hz):
        if not 0 <= pin < 8:
            raise ValueError("DHT11 needs a bidirectional pad (0 to 7)")
        self.host, self.sm = host, sm
        self.poll_limit = int(clk_hz * 0.030)         # start plus reply, even at one poll per clock
        c = SMConfig.for_program(prog)
        c.set_set_pins(pin, 1).set_in_pins(pin).set_in_shift(False, False, 32)
        c.set_clkdiv(clk_hz / 500_000)
        c.set_watchdog(prog.public["timeout"], 6)       # 128 us, longest reply pulse 88 us
        host.load_program(prog, sm)
        host.sm_init(sm, c, initial_pc=prog.public["start"])
        host.sm_set_pindirs(sm, 0, 1 << pin)
        host.sm_set_pins(sm, 0, 1 << pin)
        host.set_enabled(1 << sm)

    def read(self):
        """Return (relative humidity in percent, temperature in degrees C)."""
        self.host.put_blocking(self.sm, 312)           # 313 turns, about 20 ms
        frame = 0
        for _ in range(2):
            part = self.host.get_blocking(self.sm, timeout=self.poll_limit)
            if part == 0xFFFFFFFF:
                raise TimeoutError("incomplete DHT11 reply")
            frame = (frame << 20) | part
        rh, fraction, degrees, tenths, checksum = frame.to_bytes(5, "big")
        if (rh + fraction + degrees + tenths) & 255 != checksum:
            raise ValueError("bad DHT11 checksum")
        temperature = degrees + (tenths & 127) / 10
        return rh + fraction / 10, -temperature if tenths & 128 else temperature
