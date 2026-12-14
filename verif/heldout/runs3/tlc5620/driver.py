"""TLC5620 controller for a 40 MHz Mimic. Connect four consecutive pads
to DATA, CLK, LOAD and LDAC, with level translation as needed.
"""
from mimic.host import SMConfig


class Tlc5620:
    def __init__(self, host, sm, prog, data=0, buffered=False, padded=False):
        """Use 11 clocks per write, or 16 with five leading zeros if padded.
        With buffered=True, LDAC stays high until a write marked commit.
        Otherwise LDAC stays low and every LOAD updates one channel.
        """
        if not 0 <= data <= 4:
            raise ValueError("use four consecutive bidirectional pads in 0..7")
        self.host, self.sm = host, sm
        self.buffered = buffered
        self.width = 16 if padded else 11
        cfg = SMConfig.for_program(prog)
        cfg.set_out_pins(data, 1).set_sideset_pins(data + 1).set_set_pins(data + 3, 1)
        cfg.set_out_shift(False, False, 32).set_fifo_join("tx")
        cfg.set_clkdiv_int_frac(5)
        host.load_program(prog, sm)
        host.sm_init(sm, cfg)
        mask = 0xF << data
        idle = 0b1100 if buffered else 0b0100
        host.sm_set_pins(sm, idle << data, mask)
        host.sm_set_pindirs(sm, mask, mask)
        host.set_enabled(1 << sm)

    def write(self, channel, code, gain=1, commit=False):
        """Queue a write to channel 0..3 (A..D). Commit on the last write
        of a buffered group to update all DACs together.
        """
        if not 0 <= channel <= 3 or not 0 <= code <= 255 or gain not in (1, 2):
            raise ValueError("expected channel 0..3, code 0..255 and gain 1 or 2")
        if commit and not self.buffered:
            raise ValueError("commit requires buffered mode")
        command = (channel << 9) | ((gain - 1) << 8) | code
        # Place the serial field immediately below the four-bit loop count.
        word = ((self.width - 1) << 28) | (command << (28 - self.width))
        if commit:
            word |= 1 << (27 - self.width)
        self.host.put_blocking(self.sm, word)
