"""Modbus RTU: host drivers for sw/examples/modbus.pio (sending) and
sw/examples/modbus_rx.pio (receiving), and a small Modbus device made of
the two.

The chip's CRC unit makes and checks the CRC-16 of every frame; nothing here
computes one. Each half-duplex line uses one of the two units. A second
device needs its own route and CRC result pin (test_together.py).

    dev = ModbusDevice(host, progs, rx_pin=1, tx_pin=0, div=..., address=0x11)
    dev.registers[0] = 1234
    while True:
        dev.poll()              # answers what is addressed to it

`div` is clocks per tick; a bit is eight ticks, so baud = clock / (8 div).
"""
from .. import isa
from .. import regs as R
from ..host import SMConfig, _check

GOOD, BAD = 0x3FFFFFFF, 0xFFFFFFFF          # what modbus_rx sends after a frame


def crc_setup(host):
    """CRC-16/MODBUS in both parameter sets: polynomial 0x8005, start value
    all ones, sent as it is. A frame with its CRC leaves the unit at 0."""
    host.crc_config(0, 16, 0x8005, init_ones=True)
    host.crc_config(1, 16, 0x8005, init_ones=True)


class ModbusTx:
    def __init__(self, host, sm, prog, pin, div):
        self.host, self.sm = host, sm
        crc_setup(host)
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(pin, 1).set_sideset_pins(pin).set_set_pins(24, 3)
        c.set_out_shift(True, False, 32).set_crc().set_clkdiv(div)
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 1 << pin, 1 << pin)          # the line rests high
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        host.set_enabled(1 << sm)

    def send(self, frame):
        """A frame without its CRC: the chip appends it."""
        if not 1 <= len(frame) <= 1 << 32:
            raise ValueError("Modbus frame length must be 1..4294967296 bytes")
        for byte in frame:
            _check(byte, 255, "Modbus frame byte")
        self.host.put_blocking(self.sm, len(frame) - 1)
        for byte in frame:
            self.host.put_blocking(self.sm, byte)

    def idle(self):
        """Has everything handed over left the pin?"""
        return (self.host.tx_empty(self.sm)
                and self.host.bus.read(R.sm_reg(self.sm, R.SM_ADDR)) & 31 == 0)


class ModbusRx:
    def __init__(self, host, sm, prog, pin, div):
        self.host, self.sm, self.prog = host, sm, prog
        crc_setup(host)
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(pin).set_jmp_pin(24).set_set_pins(24, 3)
        c.set_in_shift(True, True, 8).set_fifo_join("rx")
        c.set_crc().set_watchdog(prog.public["end"], 8).set_clkdiv(div)
        self.cfg = c
        self.buf = bytearray()
        self.listen()

    def listen(self):
        """Start afresh: at the top of the program, the CRC unit switched on."""
        self.host.set_enabled(1 << self.sm, False)
        self.host.sm_init(self.sm, self.cfg, initial_pc=self.prog.public["start"])
        self.buf = bytearray()
        self.host.set_enabled(1 << self.sm)

    def stop(self):
        """Stop listening and give up the CRC unit, so that a transmitter
        can have it."""
        self.host.set_enabled(1 << self.sm, False)
        self.host.sm_exec(self.sm, isa.encode_set(isa.SET_PINS, 0))

    def poll(self):
        """Frames that have ended since the last call, each as
        (bytes without the CRC, whether the CRC was right)."""
        frames = []
        while not self.host.rx_empty(self.sm):
            word = self.host.get(self.sm)
            if word & 0xFFFFFF:                            # an end-of-frame word
                frames.append((bytes(self.buf[:-2]), word == GOOD))
                self.buf = bytearray()
            else:
                self.buf.append(word >> 24)
        return frames


class ModbusDevice:
    """A Modbus device (the answering side) with a table of 16-bit holding
    registers: it answers "read holding registers" (function 3) and "write
    single register" (function 6), multiple write (16) and mask write (22).
    It refuses other functions with exception 1
    and addresses outside the table with exception 2, and is silent for
    other devices' addresses and for frames whose CRC is wrong."""

    def __init__(self, host, progs, rx_pin, tx_pin, div, address=1, registers=16, rx_sm=0, tx_sm=1):
        self.address, self.registers = address, [0] * registers
        self.tx = ModbusTx(host, tx_sm, progs["modbus_tx"], tx_pin, div)
        self.rx = ModbusRx(host, rx_sm, progs["modbus_rx"], rx_pin, div)
        self.wait = None                                   # called while a reply is going out

    def answer(self, frame):
        """The reply to a request, or None for silence."""
        if len(frame) < 2 or frame[0] != self.address:
            return None
        fn = frame[1]
        if fn in (16, 22):
            invalid = bytes([self.address, fn | 0x80, 3])
            if len(frame) < 7:
                return invalid
            at = (frame[2] << 8) | frame[3]
            value = (frame[4] << 8) | frame[5]
            if fn == 16:
                if not 1 <= value <= 123 or frame[6] != 2 * value or len(frame) != 7 + frame[6]:
                    return invalid
                if at + value > len(self.registers):
                    return bytes([self.address, 0x90, 2])
                # Validate the whole range before changing the first register.
                self.registers[at:at + value] = [(frame[i] << 8) | frame[i+1]
                                                 for i in range(7, len(frame), 2)]
                return frame[:6]
            if len(frame) != 8:
                return invalid
            if at >= len(self.registers):
                return bytes([self.address, 0x96, 2])
            select = (frame[6] << 8) | frame[7]
            self.registers[at] = (self.registers[at] & value) | (select & ~value)
            return frame
        if fn not in (3, 6):
            return bytes([self.address, fn | 0x80, 1])
        if len(frame) != 6:
            return bytes([self.address, fn | 0x80, 3])
        at, value = (frame[2] << 8) | frame[3], (frame[4] << 8) | frame[5]
        if fn == 6:
            if at >= len(self.registers):
                return bytes([self.address, 0x86, 2])
            self.registers[at] = value
            return frame
        if not 1 <= value <= 125 or at + value > len(self.registers):
            return bytes([self.address, 0x83, 2])
        out = bytearray([self.address, 3, 2 * value])
        for r in self.registers[at:at + value]:
            out += bytes([r >> 8, r & 0xFF])
        return bytes(out)

    def poll(self):
        """Answer what has arrived. Returns the requests answered."""
        done = []
        for frame, good in self.rx.poll():
            reply = self.answer(frame) if good else None
            if reply is None:
                continue
            self.rx.stop()                                 # the transmitter needs the CRC unit
            self.tx.send(reply)
            while not self.tx.idle():
                if self.wait is not None:
                    self.wait()
            self.rx.listen()
            done.append(frame)
        return done
