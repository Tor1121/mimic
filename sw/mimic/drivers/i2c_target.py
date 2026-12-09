"""I2C target: host driver for sw/examples/i2c_target.pio. The chip is the
device with an address; a controller elsewhere makes the clock. Three
machines: one watches for START and STOP, one takes the address and what is
written to us, one sends what is read from us."""
from .. import isa
from .. import regs as R
from ..host import SMConfig


class I2CTarget:
    START, SEND, STOP = 4, 5, 0          # IRQ flags (see the program)

    def __init__(self, host, progs, sda, address, sms=(0, 1, 2)):
        """progs: the assembled i2c_target.pio. sda: the pad of SDA; SCL is
        the next one. address: seven bits. sms: the three machines, in the
        order watch, target, answer."""
        self.host = host
        self.watch, self.target, self.answer = sms
        scl = sda + 1
        p = progs["i2c_watch"]
        host.load_program(p, self.watch)
        c = SMConfig.for_program(p)
        c.set_in_pins(sda).set_jmp_pin(scl).set_clkdiv_int_frac(1)
        host.sm_init(self.watch, c)

        p = progs["i2c_target"]
        host.load_program(p, self.target)
        c = SMConfig.for_program(p)
        c.set_in_pins(sda).set_out_pins(sda, 1).set_set_pins(sda, 1)
        c.set_jmp_pin(R.VPIN_IRQ_LSB + self.START)
        c.set_in_shift(False, False, 32).set_out_shift(False, False, 9).set_clkdiv_int_frac(1)
        host.sm_init(self.target, c, initial_pc=p.public["idle"])
        host.put(self.target, address << 1)                              # Y: the address byte of a write to us
        host.sm_exec(self.target, isa.encode_pull())
        host.sm_exec(self.target, isa.encode_mov(isa.MOV_DST_NAMES.index("y"), isa.MOV_OP_NONE, isa.SRC_OSR))

        p = progs["i2c_answer"]
        host.load_program(p, self.answer)
        c = SMConfig.for_program(p)
        c.set_in_pins(sda).set_out_pins(sda, 1).set_set_pins(sda, 1).set_jmp_pin(sda)
        c.set_out_shift(False, False, 32).set_clkdiv_int_frac(1)
        self._answer_config(c, sda)
        host.sm_init(self.answer, c)

        both = (1 << sda) | (1 << scl)
        host.sm_set_pins(self.target, 0, both)                           # the latches hold 0: a pad that drives, drives low
        host.sm_set_pindirs(self.target, 0, both)
        host.bus.write(R.IRQ, (1 << self.START) | (1 << self.SEND) | (1 << self.STOP))
        host.set_enabled(sum(1 << s for s in sms))

    def _answer_config(self, c, sda):
        """For a driver that puts another program in the place of
        i2c_answer: its settings beyond the ones above."""

    def queue(self, data):
        """Bytes for the controller to read from us, in order (the FIFO
        holds four)."""
        for b in bytes(data):
            self.host.put(self.answer, (~b & 0xFF) << 24)

    def received(self):
        """The bytes written to us so far."""
        out = bytearray()
        while not self.host.rx_empty(self.target):
            out.append(self.host.get(self.target) & 0xFF)
        return bytes(out)

    def stopped(self):
        """A STOP has been seen since this was last asked."""
        bus = self.host.bus
        if not (bus.read(R.IRQ) >> self.STOP) & 1:
            return False
        bus.write(R.IRQ, 1 << self.STOP)
        return True
