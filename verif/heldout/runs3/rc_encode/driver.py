"""PT2262 RF encoder. Supply the address in pin order from A0, data MSB first."""
from mimic.host import SMConfig


def pack(address, data=""):
    """Pack one pair per pin, first pulse in the low bit of its pair."""
    if len(address) + len(data) != 12 or len(data) > 6:
        raise ValueError("12 pins in total, of which 0 to 6 may be data")
    pairs = {"0": 0b00, "1": 0b11, "f": 0b10}
    if any(c not in pairs for c in address) or any(c not in "01" for c in data):
        raise ValueError("address must use 0, 1 or f and data must use 0 or 1")
    return sum(pairs[c] << (2 * i) for i, c in enumerate(address + data))


class RcEncode:
    def __init__(self, host, sm, prog, dout, clk_hz=40_000_000, osc_hz=50_000):
        if not 0 <= dout < 16 or dout == 11:
            raise ValueError("DOUT needs an output pad (0..10 or 12..15)")
        if osc_hz <= 0:
            raise ValueError("oscillator frequency must be positive")
        self.host, self.sm, self.prog = host, sm, prog
        self.dout = dout
        self.divider = 4 * clk_hz / osc_hz
        host.load_program(prog, sm)
        self._start(None)

    def _start(self, te):
        host, sm = self.host, self.sm
        c = SMConfig.for_program(self.prog)
        c.set_out_pins(self.dout, 1).set_sideset_pins(self.dout)
        c.set_out_shift(True, False, 24)
        c.set_clkdiv(self.divider)
        c.set_in_pins(31 if te is None else te)  # pin 31 always reads low
        if te is not None:
            c.set_wrap(self.prog.public["gated"], self.prog.wrap)
        host.sm_init(sm, c)
        if te is not None and te < 8:
            host.sm_set_pindirs(sm, 0, 1 << te)
        host.sm_set_pins(sm, 0, 1 << self.dout)
        host.sm_set_pindirs(sm, 1 << self.dout, 1 << self.dout)
        host.set_enabled(1 << sm)
        self.te = te

    def send(self, address, data=""):
        """Queue one four-word frame. Adjacent entries transmit without a gap."""
        if self.te is not None:
            raise ValueError("encoder is armed for external /TE")
        self.host.put_blocking(self.sm, pack(address, data))

    def arm(self, te, address, data=""):
        """While idle, switch to a fixed code triggered by active-low pad te."""
        if not (0 <= te < 8 or 11 <= te < 16) or (te < 8 and te == self.dout):
            raise ValueError("/TE needs a free input pad (0..7 or 11..15)")
        word = pack(address, data)
        self._start(te)
        self.host.put(self.sm, word)
