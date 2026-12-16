"""Chosen T=0 demonstration. External clock, pull-up and reset circuitry.
ETSI TS 102 221 Annex D example 1. No PPS or parity retransmission.
"""
from ..host import SMConfig

ATR = bytes.fromhex('3b 97 95 80 1f 42 80 31 a0 73 be 21 15')
HEADER = bytes.fromhex('00 84 00 00 04')


class T0:
    def __init__(self, host, sm, prog, pin, card, clk_hz=40e6, card_hz=3720000):
        if not 0 <= pin < 8:
            raise ValueError("I/O needs a bidirectional pad")
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_clkdiv(clk_hz * 372 / (8 * card_hz))
        c.set_in_pins(pin).set_jmp_pin(pin).set_set_pins(pin, 1).set_out_pins(pin, 1)
        c.set_in_shift(True, False, 32).set_out_shift(True, False, 32)
        host.sm_init(sm, c, initial_pc=0 if card else prog.public["request"])
        host.sm_set_pindirs(sm, 0, 1 << pin)
        host.sm_set_pins(sm, 0, 1 << pin)
        host.set_enabled(1 << sm)

    def send(self, data):
        for b in data:
            bits = b | ((bin(b).count('1') & 1) << 8)
            self.host.put_blocking(self.sm, 1 | ((511 ^ bits) << 1))

    def read(self, count):
        data = bytearray()
        for _ in range(count):
            self.host.put_blocking(self.sm, 0)
            bits = self.host.get_blocking(self.sm) >> 23
            if bin(bits).count('1') % 2:
                raise ValueError("parity")
            data.append(bits & 255)
        return bytes(data)

    def answer(self, challenge):
        """Card. Queue before reset rises. Supply four demonstration bytes."""
        if len(challenge) != 4:
            raise ValueError("expected four bytes")
        check = 0
        for b in ATR[1:]:
            check ^= b
        self.send(ATR + bytes([check]))
        if self.read(5) != HEADER:
            raise ValueError("unsupported command")
        self.send(b'\x84' + challenge + b'\x90\x00')

    def ask(self):
        """Terminal for the same card profile."""
        atr = self.read(14)
        check = 0
        for b in atr[1:]:
            check ^= b
        if atr[:-1] != ATR or check:
            raise ValueError("ATR")
        self.send(HEADER)
        response = self.read(7)
        if response[0] != 0x84 or response[-2:] != b'\x90\x00':
            raise ValueError("unexpected response")
        return response[1:5]
