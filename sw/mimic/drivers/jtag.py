"""JTAG master: host driver for sw/examples/jtag.pio.

The program clocks {TDI, TMS} pairs out and TDO in, 16 TCK cycles per FIFO
word. This driver turns TAP operations into those pairs.
"""
from ..host import SMConfig


class JtagMaster:
    def __init__(self, host, sm, prog, pin_tdi, pin_tdo, pin_tck, base=0, clkdiv=1):
        """TMS is the pin after TDI."""
        self.host, self.sm = host, sm
        host.load_program(prog, base)
        c = SMConfig.for_program(prog, base)
        c.set_out_pins(pin_tdi, 2).set_in_pins(pin_tdo).set_sideset_pins(pin_tck)
        c.set_out_shift(True, True, 32).set_in_shift(True, True, 16)
        c.set_clkdiv(clkdiv)
        host.sm_init(sm, c)
        mask = (3 << pin_tdi) | (1 << pin_tck)
        host.sm_set_pins(sm, 0, mask)
        host.sm_set_pindirs(sm, mask, mask)
        host.set_enabled(1 << sm)

    def clock(self, cycles):
        """Run TCK cycles given as (tms, tdi) tuples; returns the TDO bit
        sampled in each. Pads with idle cycles to a whole FIFO word, which is
        harmless in Run-Test/Idle, where every public method ends."""
        cycles = list(cycles)
        n = len(cycles)
        cycles += [(0, 0)] * (-n % 16)
        tdo = []
        for i in range(0, len(cycles), 16):
            word = 0
            for k, (tms, tdi) in enumerate(cycles[i:i + 16]):
                word |= (tdi | (tms << 1)) << (2 * k)
            self.host.put_blocking(self.sm, word)
            got = self.host.get_blocking(self.sm) >> 16
            tdo += [(got >> k) & 1 for k in range(16)]
        return tdo[:n]

    # ---- TAP operations; each starts and ends in Run-Test/Idle -----------------
    def reset(self):
        """Test-Logic-Reset from any state, then Run-Test/Idle."""
        self.clock([(1, 0)] * 5 + [(0, 0)])

    def _scan(self, to_shift, value, nbits):
        bits = [(value >> i) & 1 for i in range(nbits)]
        # the last bit is shifted on the cycle that leaves the Shift state
        seq = to_shift + [(int(i == nbits - 1), b) for i, b in enumerate(bits)] + [(1, 0), (0, 0)]
        tdo = self.clock(seq)[len(to_shift):len(to_shift) + nbits]
        return sum(b << i for i, b in enumerate(tdo))

    def shift_ir(self, value, nbits):
        """Load the instruction register; returns what was shifted out."""
        return self._scan([(1, 0), (1, 0), (0, 0), (0, 0)], value, nbits)

    def shift_dr(self, value, nbits):
        """Exchange the selected data register; returns its old contents."""
        return self._scan([(1, 0), (0, 0), (0, 0)], value, nbits)
