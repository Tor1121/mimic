"""Chosen S.BUS, one standard 25-byte frame per call. Host sets cadence."""
from ..host import SMConfig


class SbusTx:
    def __init__(self, host, sm, prog, pin, clk_hz=40e6):
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_clkdiv(clk_hz / 800000)
        c.set_out_pins(pin, 1).set_sideset_pins(pin)
        c.set_out_shift(True, False, 32)
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 0, 1 << pin)
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        host.set_enabled(1 << sm)

    def send(self, channels, flags=0):
        if len(channels) != 16 or any(not 0 <= x < 2048 for x in channels) or not 0 <= flags < 16:
            raise ValueError("expected sixteen 11-bit channels and four flags")
        packed = sum(x << (11 * i) for i, x in enumerate(channels))
        for b in b'\x0f' + packed.to_bytes(22, 'little') + bytes([flags, 0]):
            self.host.put_blocking(self.sm, ~(b | ((bin(b).count('1') & 1) << 8)) & 511)


class SbusRx:
    def __init__(self, host, sm, prog, pin, clk_hz=40e6):
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_clkdiv(clk_hz / 800000)
        c.set_in_pins(pin).set_in_shift(True, False, 32)
        host.sm_init(sm, c)
        host.set_enabled(1 << sm)

    def receive(self):
        """Start in the interframe gap. Drain the FIFO as characters arrive."""
        words = [~(self.host.get_blocking(self.sm) >> 21) & 2047 for _ in range(25)]
        if any(w >> 9 != 3 or bin(w).count('1') % 2 for w in words):
            raise ValueError("bad stop or parity")
        frame = bytes(w & 255 for w in words)
        if frame[0] != 15 or frame[23] > 15 or frame[24]:
            raise ValueError("bad frame")
        packed = int.from_bytes(frame[1:23], 'little')
        return [(packed >> (11 * i)) & 2047 for i in range(16)], frame[23]
