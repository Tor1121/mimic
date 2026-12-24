"""What the parts tests share (parts_tests.py): the time, a limit on it, and
the calls that set up a machine.

No test may hang. The chip's own watchdogs bound most waits, and `Limited`
bounds the rest: it stands between the drivers and the bus, and after its
time every further access raises OutOfTime. Every loop that waits for
the chip has to ask the chip, so every loop ends.
"""
import time

from mimic import isa, regs as R
from mimic.host import SMConfig

if hasattr(time, "ticks_us"):                       # MicroPython
    now_ms, now_us, sleep_ms, since = time.ticks_ms, time.ticks_us, time.sleep_ms, time.ticks_diff
else:
    def now_ms():
        return int(time.monotonic() * 1000)

    def now_us():
        return int(time.monotonic() * 1000000)

    def sleep_ms(ms):
        time.sleep(ms / 1000)

    def since(new, old):
        return new - old

COUNT_DOWN = 0x0040                                 # jmp x-- 0


class OutOfTime(Exception):
    """Not a TimeoutError: a test may expect one of those from a silent part
    and go on, but this one has to end it."""


class Limited:
    """A bus that stops answering after `ms` milliseconds."""

    def __init__(self, bus, ms):
        self._bus, self._start, self._ms = bus, now_ms(), ms

    def _check(self):
        if since(now_ms(), self._start) > self._ms:
            raise OutOfTime("the time limit of %d s is over" % (self._ms // 1000))

    def read(self, addr):
        self._check()
        return self._bus.read(addr)

    def write(self, addr, data):
        self._check()
        self._bus.write(addr, data)

    def __getattr__(self, name):
        return getattr(self._bus, name)


class Until:
    """A shorter limit inside a test: `while not late.over(): ...`"""

    def __init__(self, ms):
        self._start, self._ms = now_ms(), ms

    def over(self):
        return since(now_ms(), self._start) >= self._ms


def clock_hz(host, ms=100):
    """The chip's clock, counted by a one-instruction program against the
    Pico's. A wrong FPGA image is found here and not in a puzzling test."""
    host.load_program([COUNT_DOWN], 0)
    host.sm_init(0, SMConfig().set_wrap(0, 0))
    host.sm_exec(0, isa.encode_mov(isa.MOVD_X, isa.MOV_OP_INVERT, isa.SRC_NULL))
    host.set_enabled(1)
    start = now_us()
    sleep_ms(ms)
    host.set_enabled(1, False)
    stop = now_us()
    return (0xFFFFFFFF - host.bus.read(R.sm_reg(0, R.SM_DBG_X))) * 1000000 // max(1, since(stop, start))


def machine(host, sm, prog, pc=0, enable=True, **settings):
    """Load a program and set its machine up. The settings are those of
    SMConfig without their set_: in_pins=(3,), clkdiv=(6,) and so on."""
    c = SMConfig.for_program(prog)
    for name in settings:
        getattr(c, "set_" + name)(*settings[name])
    host.load_program(prog, sm)
    host.sm_init(sm, c, initial_pc=pc)
    if enable:
        host.set_enabled(1 << sm)


def drive(host, sm, levels):
    """Make pads outputs, each at its first level. `sm` is a stopped machine."""
    mask = value = 0
    for pad in levels:
        mask |= 1 << pad
        value |= levels[pad] << pad
    host.sm_set_pins(sm, value, mask)
    if mask & 0xFF:
        host.sm_set_pindirs(sm, mask & 0xFF, mask & 0xFF)


def store_write(host, addr, words):
    """16-bit words into the chip's store."""
    host.bus.write(R.STORE_PTR, addr)
    for w in words:
        host.bus.write(R.STORE_DATA, w)


def store_send(host, sm, addr, count):
    """`count` 32-bit entries, two store words each and the low half first,
    from the store to a machine's queue. The chip does it by itself."""
    host.bus.write(R.STREAM_TX, addr | ((addr + 2 * count) % 1024) << 16 | sm << 28
                   | 1 << R.STREAM_WIDE_LSB | 1 << 31)


def store_sent(host):
    """Wait until the store has handed everything over."""
    while host.bus.read(R.STREAM_TX) >> 31:
        pass


def stalled(host, sm):
    """Wait until a sending machine has nothing left and waits for more."""
    flag = 1 << (R.FDEBUG_TXSTALL_LSB + sm)
    host.bus.write(R.FDEBUG, flag)
    while not host.bus.read(R.FDEBUG) & flag:
        pass


def verdict(ok):
    return "correct" if ok else "WRONG"


def hexs(data):
    return " ".join("%02x" % b for b in data) if data else "nothing"
