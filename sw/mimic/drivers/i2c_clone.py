"""Capture and clone: host drivers for sw/examples/i2c_clone.pio, with the
target programs of sw/examples/i2c_target.pio.

`I2CListener` makes the chip take down everything that passes on an I2C
bus without driving it. `learn()` turns what it took down into a table of
what each device answered. `I2CClone` makes the chip be one of those
devices: a target at the same address that gives the same answers.

By default the clone replays. With registers=True it models an 8-bit
pointer device instead. In replay mode, after the bytes a controller
wrote to the device, it answers the bytes the device was seen to answer
after those same bytes, in the order it gave them. It knows nothing the
listener did not see and it does not model what is inside the device:

- a read after a write the listener never saw gets 0xFF, as does a read
  that goes on past what was seen;
- what is written to it is acknowledged and kept for the host, and
  changes none of its answers;
- a value that changes by itself (a temperature, a counter) is given as it
  was when the listener heard it.
"""
from collections import namedtuple

from .. import regs as R
from ..host import SMConfig
from .i2c_target import I2CTarget

Transfer = namedtuple("Transfer", "address read acked data")     # data: [(byte, acknowledged), ...]


class Overrun(Exception):
    """The host fetched too slowly and the listener missed clock edges."""


class I2CListener:
    START = 4                            # the IRQ flag i2c_watch raises at a START

    def __init__(self, host, watch, listen, sda, sms=(0, 1)):
        """watch: `i2c_watch` of i2c_target.pio, assembled. listen:
        `i2c_listen`. sda: the pad of SDA; SCL is the next one. sms: the
        two machines."""
        self.host = host
        self.sm_watch, self.sm = sms
        scl = sda + 1
        host.load_program(watch, self.sm_watch)
        c = SMConfig.for_program(watch)
        c.set_in_pins(sda).set_jmp_pin(scl).set_clkdiv_int_frac(1)
        host.sm_init(self.sm_watch, c)

        host.load_program(listen, self.sm)
        c = SMConfig.for_program(listen)
        c.set_in_pins(sda).set_jmp_pin(R.VPIN_IRQ_LSB + self.START)
        c.set_in_shift(False, True, 9).set_fifo_join("rx").set_clkdiv_int_frac(1)
        c.set_host_width(16)                                             # a word is nine bits, or all ones
        host.sm_init(self.sm, c, initial_pc=listen.public["idle"])
        host.bus.write(R.IRQ, 1 << self.START)
        host.bus.write(R.FDEBUG, 1 << (R.FDEBUG_RXSTALL_LSB + self.sm))
        host.set_enabled((1 << self.sm_watch) | (1 << self.sm))

    _capture = None

    def buffer(self, count=1023):
        """Reserve one store word per START or byte. Read once after STOP."""
        from ._capture import Capture
        if self._capture is not None:
            raise RuntimeError("finish the previous capture first")
        self._capture = Capture(self.host, self.sm, count)

    def read(self):
        """What has passed since the last call: "S" for a START, and
        (byte, acknowledged) for each byte, in order. Raises Overrun if the
        chip had to wait for the host at any time since the start."""
        if self._capture is not None:
            capture, self._capture = self._capture, None
            try:
                words = capture.finish()
            except OverflowError as error:
                raise Overrun(str(error)) from error
        else:
            words = []
            while not self.host.rx_empty(self.sm):
                words.append(self.host.get(self.sm) & 0xFFFF)
            if (self.host.bus.read(R.FDEBUG) >> (R.FDEBUG_RXSTALL_LSB + self.sm)) & 1:
                raise Overrun("the listener's queue filled: bytes were lost")
        return ["S" if w == 0xFFFF else ((w >> 1) & 0xFF, not w & 1) for w in words]


def transfers(events):
    """Split what a listener (or a decoder of the wires) reported into
    transfers, one for each START. A "P" is passed over."""
    out, cur = [], None
    for e in events:
        if e == "S":
            cur = []
            out.append(cur)
        elif e != "P" and cur is not None:
            cur.append(e)
    result = []
    for t in out:
        if t:
            (first, acked), data = t[0], t[1:]
            result.append(Transfer(first >> 1, bool(first & 1), acked, data))
    return result


def learn(events):
    """{address: {bytes written: bytes answered}}: for every device that
    acknowledged its address, what it gave to the reads that followed a
    write, under the bytes of that write (b"" for reads before any write).
    Several reads after one write are joined in the order they came. If
    the same bytes are written again later, what followed the later write
    is what counts."""
    table, key, again = {}, {}, {}
    for t in transfers(events):
        if not t.acked:
            continue
        answers = table.setdefault(t.address, {})
        if t.read:
            k = key.get(t.address, b"")
            got = bytes(b for b, _ in t.data)
            answers[k] = got if again.get(t.address, True) else answers.get(k, b"") + got
            again[t.address] = False
        else:
            key[t.address] = bytes(b for b, ok in t.data if ok)
            again[t.address] = True
    return table


class _WaitingTarget(I2CTarget):
    NEED = 1                             # the IRQ flag i2c_answer_wait raises when it wants a byte

    def _answer_config(self, c, sda):
        c.set_sideset_pins(sda + 1).set_clkdiv_int_frac(2)


class I2CClone:
    """The chip as the device at `address`, answering from `answers`
    ({bytes written: bytes to answer}: one device's entry of `learn()`).

    The host has to come by: each `service()` takes what the controller
    wrote and, if the chip is holding the clock and asking for a byte,
    gives it the next one. A byte read from the clone is never late,
    because the controller waits while the clock is held: a slow host
    makes a slow device.

    Writes are not held up, and that sets how often the host must come.
    The chip keeps four written bytes for the host, and the host learns
    that a write has ended from a flag, not from the order of things. So
    between the end of one write and the first byte of the next write the
    host must have come by once (a read in between also tells it), or it
    takes the two writes for one and has no answer for them: about twenty
    bit times, 0.2 ms at 100 kHz.

    With registers=True, learn an 8-bit pointer device instead. One-byte
    keys seed consecutive registers, wrapping at 256. Missing bytes start
    at FF. Writes set the pointer and replace successive bytes. The host
    may also change registers between transactions. The same host service
    interval and four-byte receive limit apply.

    `written`: the bytes of the last write. `log`: every write, in order.
    """

    def __init__(self, host, target_progs, answer_wait, sda, address, answers, sms=(0, 1, 2), registers=False):
        """target_progs: i2c_target.pio, assembled. answer_wait:
        `i2c_answer_wait` of i2c_clone.pio."""
        self.host = host
        self.answers = {bytes(k): bytes(v) for k, v in answers.items()}
        self.registers = None
        if registers:
            self.registers = bytearray(b"\xff" * 256)
            for key, values in self.answers.items():
                if len(key) == 1:
                    for offset, byte in enumerate(values):
                        self.registers[(key[0] + offset) & 255] = byte
            self.pointer = 0
        self.written, self.log = b"", []
        self._fresh = True               # the next byte written begins a new write
        self._at = 0                     # how many bytes of the answer have been given
        host.bus.write(R.IRQ, 1 << _WaitingTarget.NEED)
        self.target = _WaitingTarget(host, dict(target_progs, i2c_answer=answer_wait), sda, address, sms)

    def service(self):
        """One visit of the host."""
        t = self.target
        new = t.received()
        if new:
            if self._fresh:
                self.written = b""
                self.log.append(b"")
            if self.registers is not None:
                for i, byte in enumerate(new):
                    if self._fresh and i == 0:
                        self.pointer = byte
                    else:
                        self.registers[self.pointer] = byte
                        self.pointer = (self.pointer + 1) & 255
            self.written += new
            self.log[-1] = self.written
            self._fresh, self._at = False, 0
        flags = self.host.bus.read(R.IRQ)
        if (flags >> t.STOP) & 1:
            self.host.bus.write(R.IRQ, 1 << t.STOP)
            self._fresh = True
        if (flags >> t.NEED) & 1:
            if self.registers is not None:
                byte = self.registers[self.pointer]
                self.pointer = (self.pointer + 1) & 255
            else:
                answer = self.answers.get(self.written, b"")
                byte = answer[self._at] if self._at < len(answer) else 0xFF
                self._at += 1
            self.host.bus.write(R.IRQ, 1 << t.NEED)                      # first the flag, then the byte:
            t.queue(bytes([byte]))                                       # the chip cannot ask again before it has this one
            self._fresh = True                                           # after a read, whatever is written is a new write
