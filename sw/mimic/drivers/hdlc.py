"""HDLC on a clocked line: host drivers for sw/examples/hdlc.pio.

    tx = HdlcTx(host, sm, progs["hdlc_tx"], data_pin, clock_pin, div)
    tx.send(b"some bytes")

    rx = HdlcRx(host, sm, progs["hdlc_rx"], data_pin)      # the clock on the next pin
    for frame, good in rx.poll():
        ...

The chip stuffs, makes the frame check and checks it; nothing here computes
a CRC over a frame. For simultaneous traffic route the sender to
the second CRC unit before starting either machine (test_together.py).
"""
from .. import regs as R
from ..host import SMConfig, _check

POLY, WIDTH = 0x1021, 16


def residue():
    """What the CRC unit holds when a flag has been recognised after a good
    frame. A good frame with its check leaves 0x1D0F (the constant of
    CRC-16/X-25, in the order the bits travel); then the flag's 0 and five
    of its ones go through before the sixth one shows it to be a flag."""
    reg = 0x1D0F
    for bit in (0, 1, 1, 1, 1, 1):
        top = (reg >> 15) ^ bit
        reg = ((reg << 1) & 0xFFFF) ^ (POLY if top else 0)
    return reg


def crc_setup(host):
    for which in (0, 1):
        host.crc_config(which, WIDTH, POLY, residue=residue(), init_ones=True, send_inverted=True)


class HdlcTx:
    def __init__(self, host, sm, prog, data, clock, div=1):
        self.host, self.sm = host, sm
        crc_setup(host)
        host.coder_config(nrzi=False, stuff=5, idle=1)
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(data, 1).set_sideset_pins(clock).set_set_pins(24, 3)
        c.set_out_shift(True, True, 32).set_coder().set_crc().set_clkdiv(div)
        host.sm_init(sm, c)
        both = (1 << data) | (1 << clock)
        host.sm_set_pins(sm, both, both)                  # both wires rest high
        host.sm_set_pindirs(sm, both, both)
        host.set_enabled(1 << sm)

    def send(self, data):
        """A frame: the chip adds flags, stuffing and the frame check."""
        if not 1 <= len(data) <= 1 << 28:
            raise ValueError("HDLC frame length must be 1..268435456 bytes")
        for byte in data:
            _check(byte, 255, "HDLC frame byte")
        put = self.host.put_blocking
        put(self.sm, (8 * len(data) - 1) << 1)
        for k in range(0, len(data), 4):
            put(self.sm, int.from_bytes(data[k:k + 4], "little"))

    def idle(self):
        return (self.host.tx_empty(self.sm)
                and self.host.bus.read(R.sm_reg(self.sm, R.SM_ADDR)) & 31 == 0)


class HdlcRx:
    def __init__(self, host, sm, prog, data, div=1):
        self.host, self.sm = host, sm
        self.ok_bit = 24 - data
        crc_setup(host)
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(data).set_jmp_pin(data).set_set_pins(24, 3)
        c.set_in_shift(True, True, 8).set_fifo_join("rx").set_crc().set_clkdiv(div)
        host.sm_init(sm, c)
        host.set_enabled(1 << sm)
        self.buf = bytearray()

    def poll(self):
        """Frames that have ended since the last call: (data, whether the
        frame check was right). If the line is joined in the middle of a
        frame, what is left of that frame comes first, marked wrong."""
        frames = []
        while not self.host.rx_empty(self.sm):
            word = self.host.get(self.sm)
            if word & 0xFFFFFF:                            # a flag
                if len(self.buf) >= 2:
                    frames.append((bytes(self.buf[:-2]), bool((word >> self.ok_bit) & 1)))
                self.buf = bytearray()
            else:
                self.buf.append(word >> 24)
        return frames
