"""I2C target: host driver for sw/examples/i2c_target.pio. The chip is the
device with an address; a controller elsewhere makes the clock. Three
machines: one watches for START and STOP, one takes the address and what is
written to us, one sends what is read from us."""
from .. import isa
from .. import regs as R
from ..host import SMConfig, _check


def _stretch(prog, c, scl, receive):
    """Use optional side-set on the SCL direction. The FIFO instruction
    holds the clock low, even during a stall. Release only after the next
    OUT has set SDA for the ACK or first data bit, with five clocks of
    setup. Leave the caller's program intact, including its wrap points.
    """
    words = list(prog.instructions)
    fifo = isa.encode_push if receive else isa.encode_pull
    put_sda = isa.encode_out(isa.OUT_PINDIRS, 1)
    rise = isa.encode_wait(1, isa.WAIT_PIN, 1)
    if (prog.sideset_size or any(w & 0x1F00 for w in words)
            or words.count(fifo(block=False)) != 1 or words.count(put_sda) != 1):
        raise ValueError("clock stretching needs the stock i2c_target.pio loops")
    i = words.index(put_sda)
    if words[i + 1:i + 2] != [rise]:
        raise ValueError("expected WAIT on SCL after OUT")
    words[words.index(fifo(block=False))] = fifo(block=True, ds=0b11000)
    words[i] = isa.encode_out(isa.OUT_PINDIRS, 1, ds=4)
    words[i + 1] = isa.encode_wait(1, isa.WAIT_PIN, 1, ds=0b10000)
    if receive:
        # The address comparison takes most of a short low period. Start
        # holding SCL as soon as the address matches, before driving SDA,
        # or the watcher can mistake the ACK for a new START.
        wr = words.index(isa.encode_set(isa.SET_X, 1))
        rd = words.index(isa.encode_set(isa.SET_PINDIRS, 1))
        if words[rd + 1:rd + 2] != [rise]:
            raise ValueError("expected WAIT on SCL for the read address ACK")
        words[wr] = isa.encode_set(isa.SET_X, 1, ds=0b11000)
        words[rd] = isa.encode_set(isa.SET_PINDIRS, 1, ds=0b11100)
        words[rd + 1] = words[i + 1]
    c.set_sideset_pins(scl).set_sideset(2, optional=True, pindirs=True)
    return words


class I2CTarget:
    START, SEND, STOP = 4, 5, 0          # IRQ flags (see the program)

    def __init__(self, host, progs, sda, address, sms=(0, 1, 2), stretch=False):
        """progs: the assembled i2c_target.pio. sda: the pad of SDA; SCL is
        the next one. address: seven bits. sms: the three machines, in the
        order watch, target, answer.

        With stretch=True and a controller that waits for SCL, a full
        receive queue holds the clock before the ACK. An empty answer
        queue holds it before the first bit of that byte. The host must
        make room or supply the byte to let the transfer finish. Leave
        it off to keep the old nonblocking behaviour (reads return FF
        when empty and writes to a full queue are lost).
        """
        _check(address, 127, "I2C target address")
        _check(sda, R.N_OE - 1, "I2C target SDA bidirectional pad")
        sms = tuple(sms)
        for sm in sms:
            _check(sm, host.n_sm - 1, "I2C target machine")
        if len(sms) != 3 or len(set(sms)) != 3:
            raise ValueError("I2C target needs three distinct machines")
        # SDA and SCL must both be releasable during a transfer.
        if stretch and not 0 <= sda < R.N_OE - 1:
            raise ValueError("stretching needs two adjacent bidirectional pads")
        self.host = host
        self.watch, self.target, self.answer = sms
        scl = sda + 1
        p = progs["i2c_watch"]
        host.load_program(p, self.watch)
        c = SMConfig.for_program(p)
        c.set_in_pins(sda).set_jmp_pin(scl).set_clkdiv_int_frac(1)
        host.sm_init(self.watch, c)

        p = progs["i2c_target"]
        c = SMConfig.for_program(p)
        host.load_program(_stretch(p, c, scl, True) if stretch else p, self.target)
        c.set_in_pins(sda).set_out_pins(sda, 1).set_set_pins(sda, 1)
        c.set_jmp_pin(R.VPIN_IRQ_LSB + self.START)
        c.set_in_shift(False, False, 32).set_out_shift(False, False, 9).set_clkdiv_int_frac(1)
        host.sm_init(self.target, c, initial_pc=p.public["idle"])
        host.put(self.target, address << 1)                              # Y: the address byte of a write to us
        host.sm_exec(self.target, isa.encode_pull())
        host.sm_exec(self.target, isa.encode_mov(isa.MOV_DST_NAMES.index("y"), isa.MOV_OP_NONE, isa.SRC_OSR))

        p = progs["i2c_answer"]
        c = SMConfig.for_program(p)
        host.load_program(_stretch(p, c, scl, False) if stretch else p, self.answer)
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

    _capture = None

    def buffer(self, replies, count):
        """Preload replies and reserve count incoming bytes in the store.
        Arm on an idle bus, give both streams exclusive use during traffic
        and call received() after the transaction to reclaim the queues.
        """
        from ._capture import Capture
        if self._capture is not None:
            raise RuntimeError("finish the previous capture first")
        data = bytes(replies)
        self._capture = Capture(self.host, self.target, count, self.answer, bytes(b ^ 255 for b in data))

    def queue(self, data):
        """Bytes for the controller to read from us, in order (the FIFO
        holds four)."""
        if self._capture is not None:
            raise RuntimeError("replies already buffered")
        for b in bytes(data):
            self.host.put(self.answer, (~b & 0xFF) << 24)

    def received(self):
        """The bytes written to us so far."""
        if self._capture is not None:
            capture, self._capture = self._capture, None
            return bytes(w & 255 for w in capture.finish())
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
