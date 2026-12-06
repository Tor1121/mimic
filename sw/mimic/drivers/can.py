"""CAN with 11-bit identifiers: host driver for sw/examples/can.pio.
EXPERIMENT: needs CODER_CTRL.LEVELS, which is not in the signed-off chip."""
from .. import regs as R
from ..host import SMConfig

POLY = 0x4599                       # CRC-15


def setup_units(host):
    """The two shared units as CAN wants them: stuffing on levels after five
    equal bits, idle level recessive; CRC-15 from zero, sent as it is, and
    zero again after a good frame's own CRC has gone through."""
    host.coder_config(nrzi=False, stuff=4, idle=1, levels=True)
    host.crc_config(0, 15, POLY, residue=0)
    host.crc_config(1, 15, POLY, residue=0)


class CanTx:
    def __init__(self, host, sm, prog, txd, rxd, clk_hz=24e6, bitrate=500e3):
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(txd, 1).set_set_pins(txd, 1).set_in_pins(rxd)
        c.set_sideset_pins(R.VPIN_CRC_LSB)
        c.set_out_shift(False, True, 32).set_in_shift(False, False, 32)
        c.set_clkdiv(clk_hz / (2 * bitrate)).set_coder().set_crc()
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 1 << txd, 1 << txd)          # recessive, for when the pin is driven
        host.set_enabled(1 << sm)

    def send(self, ident, data=b"", rtr=False):
        """Queue one frame (up to eight bytes; with `rtr`, a request for
        that many)."""
        assert 0 <= ident < 0x800 and len(data) <= 8
        bits = [0] + [(ident >> (10 - k)) & 1 for k in range(11)] + [int(rtr), 0, 0]
        bits += [(len(data) >> (3 - k)) & 1 for k in range(4)]
        if not rtr:
            bits += [(byte >> (7 - k)) & 1 for byte in data for k in range(8)]
        words = [len(bits) - 2]
        for i in range(0, len(bits), 32):
            chunk = bits[i:i + 32]
            words.append(sum(b << (31 - k) for k, b in enumerate(chunk)))
        for w in words:
            self.host.put_blocking(self.sm, w)

    def acknowledged(self):
        """For each frame that has gone out since the last call: was it
        acknowledged?"""
        out = []
        while not self.host.rx_empty(self.sm):
            out.append(self.host.get(self.sm) & 1 == 0)
        return out
