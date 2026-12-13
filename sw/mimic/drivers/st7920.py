"""ST7920 in four-bit parallel mode. Tie PSB high and R/W low.
Connect DB4, DB5, DB6, DB7, RS, E and XRESET to seven consecutive pads.

    lcd = St7920(host, sm, prog, db4=8, clk_hz=40e6)
    lcd.write(0x10, b"Line two")    # two half-width characters per address
"""
from ..host import SMConfig


class St7920:
    """Queue the reset and basic instruction sequence at construction.
    Writes are queued too. The machine times both strobes and busy periods.
    """
    def __init__(self, host, sm, prog, db4, clk_hz):
        if not 0 <= db4 <= 9:
            raise ValueError("need seven consecutive output pads")
        self.host, self.sm = host, sm
        # Even on a one-clock host bus, allow the full power-up wait.
        self.poll_limit = int(clk_hz * 0.050)
        c = SMConfig.for_program(prog)
        c.set_out_pins(db4, 5).set_sideset_pins(db4 + 5).set_set_pins(db4 + 6, 1)
        c.set_out_shift(True, False, 32).set_fifo_join("tx")
        c.set_clkdiv(clk_hz / 1e6)
        host.load_program(prog, sm)
        host.sm_init(sm, c)
        mask = 0x7F << db4
        host.sm_set_pins(sm, 0, mask)
        host.sm_set_pindirs(sm, mask, mask)
        host.put(sm, 2625 - 1)                       # 42 ms with reset asserted
        host.set_enabled(1 << sm)
        for command in (0x20, 0x20, 0x0C, 0x01, 0x06):
            self._send(command)

    def _send(self, byte, data=False):
        # Repeat RS on both nibbles. Allow >10 ms for clear and >100 us
        # otherwise, as in the four-bit power-on sequence.
        rs = 0x10 if data else 0
        delay = 640 if not data and byte == 1 else 7
        high = rs | (byte >> 4)
        low = rs | (byte & 15)
        word = high | (low << 5) | ((delay - 1) << 10)
        self.host.put_blocking(self.sm, word, timeout=self.poll_limit)

    def clear(self):
        self._send(0x01)

    def write(self, address, data):
        """Write complete two-byte words at a DDRAM word address (0..63)."""
        data = bytes(data)
        if not 0 <= address < 64 or len(data) % 2 or address + len(data) // 2 > 64:
            raise ValueError("write whole words within the 64-word DDRAM")
        self._send(0x80 | address)
        for byte in data:
            self._send(byte, data=True)
