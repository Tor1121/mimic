"""Host drivers for am230x.pio: the single-wire bus of the Aosong AM2302 /
DHT22 humidity and temperature sensor, from either end.

    sensor = Am230xSensor(host, sm, progs["am230x_sensor"], pin, clk_hz)
    sensor.set_reading(bytes([0x02, 0x8C, 0x01, 0x5F]))   # answered at the next start, with its check-sum

    mcu = Am230xHost(host, sm, progs["am230x_host"], pin, clk_hz)
    mcu.request()
    ...                                                   # 6 ms later
    mcu.reading()         # (the four bytes, check-sum good?) or None

The wire needs its pull-up; the pad pulls low or lets go. Each role takes
one machine. The data sheet names the four bytes "integral RH", "decimal
RH", "integral T" and "decimal T"; what number they stand for is the
business of whoever calls this, the wire carries the bytes.
"""
import pathlib

from mimic import isa
from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

BITS = 40
TICK = 1e-6                                   # both programs count microseconds


def programs():
    """The two programs of am230x.pio, by name."""
    return assemble((pathlib.Path(__file__).resolve().parent / "am230x.pio").read_text())


def checksum(data):
    """The low eight bits of the sum of the four data bytes."""
    return sum(data) & 0xFF


def _open_drain(host, sm, pin):
    host.sm_set_pins(sm, 0, 1 << pin)         # a 0 in the latch: the pad pulls low when it drives
    host.sm_set_pindirs(sm, 0, 1 << pin)      # and it does not drive yet


class Am230xSensor:
    """The chip in the sensor's place. After the constructor the host only
    has to keep a reading queued: every start on the wire takes one."""

    def __init__(self, host, sm, prog, pin, clk_hz):
        self.host, self.sm = host, sm
        _open_drain(host, sm, pin)
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(pin).set_jmp_pin(pin).set_set_pins(pin, 1)
        c.set_out_shift(False, True, 32)                  # first bit at the top; the next word comes by itself
        c.set_mov_status(False, 2)                        # "not ready": fewer than two words in TX
        c.set_clkdiv(clk_hz * TICK)
        c.set_watchdog(prog.public["start"], 9)           # low for 512 us: a start
        host.sm_init(sm, c, initial_pc=prog.public["rest"])
        # Y = 39, the bits of an answer less one. It goes through the TX FIFO
        # and stays in the output shift register, which is so "not empty" and
        # takes no word of a reading before a start has come.
        host.put(sm, BITS - 1)
        host.sm_exec(sm, isa.encode_pull())
        host.sm_exec(sm, isa.encode_mov(2, isa.MOV_OP_NONE, 7))      # mov y, osr
        host.set_enabled(1 << sm)

    def set_reading(self, data, check=None):
        """Queue one answer: four bytes as they go over the wire (integral
        RH, decimal RH, integral T, decimal T). `check`: a check-sum other
        than the right one, for testing a receiver. False if the queue is
        full (it holds two readings)."""
        data = bytes(data)
        if len(data) != 4:
            raise ValueError("a reading is four bytes")
        if self.host.tx_level(self.sm) > 2:
            return False
        self.host.put(self.sm, int.from_bytes(data, "big"))
        self.host.put(self.sm, (checksum(data) if check is None else check & 0xFF) << 24)
        return True

    def queued(self):
        """Whole readings waiting for a start."""
        return self.host.tx_level(self.sm) // 2


class Am230xHost:
    """The chip in the MCU's place: it makes the start and takes the 40 bits."""

    def __init__(self, host, sm, prog, pin, clk_hz):
        self.host, self.sm = host, sm
        _open_drain(host, sm, pin)
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(pin).set_set_pins(pin, 1)
        c.set_in_shift(False, True, 32)                   # first bit at the top; 32 bits make a word
        c.set_clkdiv(clk_hz * TICK)
        c.set_watchdog(prog.public["timeout"], 8)         # 256 us without an edge: the sensor is not there
        host.sm_init(sm, c, initial_pc=prog.public["timeout"])
        host.set_enabled(1 << sm)

    def request(self):
        """Start a reading. The data sheet asks for 2 s between two."""
        while not self.host.rx_empty(self.sm):            # what a sensor that stopped half-way left behind
            self.host.get(self.sm)
        self.host.bus.write(R.FDEBUG, 1 << (R.FDEBUG_WDT_LSB + self.sm))
        self.host.put(self.sm, BITS - 1)

    def timed_out(self):
        """The sensor did not answer, or stopped, since the last request."""
        return bool(self.host.bus.read(R.FDEBUG) >> (R.FDEBUG_WDT_LSB + self.sm) & 1)

    def raw(self):
        """The five bytes of the answer, or None if it is not (yet) there."""
        if self.host.rx_level(self.sm) < 2:
            return None
        data = self.host.get(self.sm).to_bytes(4, "big")
        return data + bytes([self.host.get(self.sm) & 0xFF])

    def reading(self):
        """(the four data bytes, whether the check-sum fits), or None."""
        got = self.raw()
        if got is None:
            return None
        return got[:4], checksum(got[:4]) == got[4]
