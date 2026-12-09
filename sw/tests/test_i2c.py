"""The official I2C master (pico-examples i2c.pio, unmodified) against an I2C
slave model, with the bus decoded independently, and the stall watchdog
turning a hung bus into an ordinary error."""
from mimic import regs as R
from mimic.drivers.i2c import I2CMaster
from mimic.peers import I2CSlave, decode_i2c

from util import Bench, official

SDA, SCL = 2, 3
ADDR = 0x50


class I2CBench(Bench):
    """The chip's two open-drain pads, a slave, and pull-ups."""

    def __init__(self, **master_args):
        super().__init__(pads=self._pads)
        self.slave = I2CSlave(ADDR)
        self.scl, self.sda = [], []
        self.master = I2CMaster(self.host, 0, official("i2c/i2c.pio", "i2c"),
                                official("i2c/i2c.pio", "set_scl_sda"), SDA, **master_args)

    def _pads(self):
        m = self.model
        out, oe = m.pads_out, m.pads_oe
        sda = (out >> SDA & 1 if oe >> SDA & 1 else 1) & self.slave.sda_out
        scl = (out >> SCL & 1 if oe >> SCL & 1 else 1) & self.slave.scl_out
        self.slave.step(scl, sda)
        self.scl.append(scl)
        self.sda.append(sda)
        return (sda << SDA) | (scl << SCL)

    def events(self):
        ev = decode_i2c(self.scl, self.sda)
        self.scl, self.sda = self.scl[-1:], self.sda[-1:]
        return ev


def test_write_then_read_back():
    b = I2CBench()
    assert b.master.write_blocking(ADDR, [0x10, 0xDE, 0xAD, 0xBE]) == 0
    assert b.slave.mem[0x10:0x13] == [0xDE, 0xAD, 0xBE]
    assert b.events() == ["S", (ADDR << 1, True), (0x10, True), (0xDE, True), (0xAD, True),
                          (0xBE, True), "P"]

    assert b.master.write_blocking(ADDR, [0x11]) == 0            # set the pointer
    assert b.master.read_blocking(ADDR, 2) == [0xAD, 0xBE]
    assert b.events() == ["S", (ADDR << 1, True), (0x11, True), "P",
                          "S", (ADDR << 1 | 1, True), (0xAD, True), (0xBE, False), "P"]


def test_absent_slave_is_reported_and_recovered_from():
    b = I2CBench()
    assert b.master.write_blocking(0x33, [1, 2, 3]) == -1
    b.run(300)                                    # the STOP queued by the recovery
    ev = b.events()
    assert ev[:2] == ["S", (0x33 << 1, False)] and ev[-1] == "P"
    assert not b.master.check_error()
    assert b.master.write_blocking(ADDR, [0x00, 0x77]) == 0      # and the bus still works
    assert b.slave.mem[0] == 0x77


def test_bus_scan():
    """i2c_bus_scan.c: a one-byte read from every address finds the slave."""
    b = I2CBench()
    found = [a for a in range(0x4C, 0x54) if b.master.read_blocking(a, 1) is not None]
    assert found == [ADDR]


def test_watchdog_turns_a_stuck_clock_into_an_error():
    """A slave that holds SCL low forever. The program waits for SCL to rise
    (`wait 1 pin, 1`) and would wait forever; the watchdog sends it to its own
    error exit, and the driver's ordinary NAK handling does the rest."""
    b = I2CBench(watchdog_log2=9)                 # 512 ticks, 16 bit times
    b.slave.hold_scl = True
    assert b.master.write_blocking(ADDR, [0x20, 0x55]) == -1
    assert b.bus.read(R.FDEBUG) >> R.FDEBUG_WDT_LSB & 1
    b.bus.write(R.FDEBUG, 1 << R.FDEBUG_WDT_LSB)
    b.slave.hold_scl = False
    b.run(200)
    b.events()
    assert b.master.write_blocking(ADDR, [0x20, 0x55]) == 0
    assert b.slave.mem[0x20] == 0x55
    assert b.events() == ["S", (ADDR << 1, True), (0x20, True), (0x55, True), "P"]


def test_without_the_watchdog_a_stuck_clock_hangs_the_machine():
    """The same fault on plain PIO: nothing ever comes back."""
    b = I2CBench()
    b.slave.hold_scl = True
    try:
        b.master.start()
        b.master.put16((ADDR << 2) | 1)
        b.master.stop()
        b.master.wait_idle(timeout=20_000)
        hung = False
    except TimeoutError:
        hung = True
    assert hung


def test_start_and_stop_are_as_long_as_the_program_makes_them():
    """The program is Raspberry Pi's, run as it is, and its timing is its
    own: SCL has 32 ticks to a period, and a START holds SDA low for 10 of
    them before SCL falls (a STOP lets SDA rise 10 after SCL has risen).
    Ten of 32 is 3.125 us at 100 kHz, where standard-mode I2C asks for 4.0;
    at 400 kHz it is 0.78 us, where 0.6 is asked. A real RP2040 running this
    program does the same. STATUS.md lists it under what is weaker, with
    the bus speed below which the standard's figure is met (78 kHz)."""
    b = I2CBench()
    b.scl, b.sda = [], []
    b.master.write_blocking(ADDR, b"\x10\xAB")
    b.run(500)
    scl, sda = b.scl, b.sda
    start = next(k for k in range(1, len(sda)) if sda[k - 1] == 1 and sda[k] == 0 and scl[k] == 1)
    hold = next(k for k in range(start, len(scl)) if scl[k] == 0) - start
    rises = [k for k in range(1, len(scl)) if scl[k - 1] == 0 and scl[k] == 1]
    stop = max(k for k in range(1, len(sda)) if sda[k - 1] == 0 and sda[k] == 1 and scl[k] == 1)
    setup = stop - max(k for k in rises if k <= stop)
    assert rises[4] - rises[3] == 32
    assert (hold, setup) == (10, 10)
