"""The official I2C master (pico-examples i2c.pio, unmodified) against an I2C
slave model, with the bus decoded independently, and the stall watchdog
turning a hung bus into an ordinary error."""
import pytest

from mimic import regs as R
from mimic.drivers.i2c import I2CMaster
from mimic.peers import I2CSlave, decode_i2c

from util import Bench, official

pytestmark = pytest.mark.usefixtures("pico_timing")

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


@pytest.mark.parametrize("clkdiv", [1, 2, 3, 8])
def test_start_and_stop_are_as_long_as_the_program_makes_them(pico_timing, clkdiv):
    """The program is Raspberry Pi's, run as it is, and its timing is its
    own: SCL has 32 ticks to a period, and a START holds SDA low for 10 of
    them before SCL falls (a STOP lets SDA rise 10 after SCL has risen).
    Ten of 32 is 3.125 us at 100 kHz, where standard-mode I2C asks for 4.0;
    at 400 kHz it is 0.78 us, where 0.6 is asked. A real RP2040 running this
    program does the same. STATUS.md lists it under what is weaker; the
    driver's standard mode, tested below, is the way around it.

    With a Pico's timing on and one clock to a tick, a period has 33 clocks.
    `WAIT 1 PIN` then finds the risen clock line a clock later, as it does on
    a Pico (verif/silicon/pio_input_age-2026-12-26.txt). From two clocks to a
    tick on, the later look falls inside the same tick."""
    from mimic import regs as R
    later = 1 if pico_timing >> R.PIO_COMPAT_INPUT_STAGE_LSB & 1 and clkdiv == 1 else 0
    b = I2CBench(clkdiv=clkdiv)
    b.scl, b.sda = [], []
    b.master.write_blocking(ADDR, b"\x10\xAB")
    b.run(500 * clkdiv)
    scl, sda = b.scl, b.sda
    start = next(k for k in range(1, len(sda)) if sda[k - 1] == 1 and sda[k] == 0 and scl[k] == 1)
    hold = next(k for k in range(start, len(scl)) if scl[k] == 0) - start
    rises = [k for k in range(1, len(scl)) if scl[k - 1] == 0 and scl[k] == 1]
    stop = max(k for k in range(1, len(sda)) if sda[k - 1] == 0 and sda[k] == 1 and scl[k] == 1)
    setup = stop - max(k for k in rises if k <= stop)
    assert {b - a for a, b in zip(rises[1:7], rises[2:8])} == {32 * clkdiv + later}
    assert (hold, setup) == (10 * clkdiv, 10 * clkdiv)


def bus_times(scl, sda, clock_ns):
    """The times standard-mode I2C names, measured on a recorded bus, each as
    the shortest one seen, in nanoseconds. `scl` and `sda` have one sample a
    chip clock."""
    t = {}

    def least(name, clocks):
        t[name] = min(t.get(name, clocks * clock_ns), clocks * clock_ns)

    rise = fall = change = stopped = None          # when SCL last rose and fell, SDA last moved, a STOP was
    event_in_high = False
    in_transfer = False
    for k in range(1, len(scl)):
        if sda[k] != sda[k - 1]:
            if scl[k] and scl[k - 1]:              # SDA moves while the clock is high: START or STOP
                event_in_high = True
                if sda[k] == 0:
                    if in_transfer:
                        least("clock high before a repeated START", k - rise)
                    elif stopped is not None:
                        least("bus free between STOP and START", k - stopped)
                    in_transfer, started = True, k
                else:
                    least("clock high before a STOP", k - rise)
                    in_transfer, stopped = False, k
            elif fall is not None and in_transfer:
                least("data held after the clock falls", k - fall)
            change = k
        if scl[k] and not scl[k - 1]:
            if in_transfer and fall is not None:
                least("clock low", k - fall)
                least("data set up before the clock rises", k - change)
            rise, event_in_high = k, False
        if scl[k - 1] and not scl[k]:
            if in_transfer and sda[k] == 0 and event_in_high:
                least("START held before the clock falls", k - started)
            elif in_transfer and not event_in_high:
                least("clock high", k - rise)
            fall = k
    return t


# what the standard asks in standard mode (NXP UM10204, table 10), in nanoseconds
STANDARD_MODE = {
    "START held before the clock falls": 4000,
    "clock high before a repeated START": 4700,
    "clock high before a STOP": 4000,
    "bus free between STOP and START": 4700,
    "clock low": 4700,
    "clock high": 4000,
    "data set up before the clock rises": 250,
    "data held after the clock falls": 0,
}


def _three_transfers(b):
    b.scl, b.sda = [], []
    assert b.master.write_blocking(ADDR, [0x10, 0xDE, 0xAD, 0xBE]) == 0
    assert b.master.write_read_blocking(ADDR, [0x11], 2) == [0xAD, 0xBE]
    assert b.master.read_blocking(ADDR, 1) is not None
    b.run(600)
    return b.scl, b.sda


def test_in_standard_mode_every_time_the_standard_names_is_met():
    """Raspberry Pi's program, unchanged, with the driver's standard mode
    and the divider it names for a 40 MHz chip (13: 96.2 kHz). A write, a
    write followed by a read after a repeated START, and a read, back to
    back; every time of the standard's table is measured on the wires."""
    clk_hz = 40_000_000
    div = I2CMaster.standard_clkdiv(clk_hz)
    assert div == 13
    b = I2CBench(standard_mode=True, clkdiv=div)
    scl, sda = _three_transfers(b)
    times = bus_times(scl, sda, 1e9 / clk_hz)
    assert set(times) == set(STANDARD_MODE)
    short = {k: (v, STANDARD_MODE[k]) for k, v in times.items() if v < STANDARD_MODE[k]}
    assert not short, short
    # and the shortest of them are what the driver's table says, in ticks
    tick = div * 1e9 / clk_hz
    assert times["START held before the clock falls"] == 20 * tick
    assert times["clock high before a STOP"] == 20 * tick
    assert times["clock low"] == 15 * tick
    assert times["clock high"] == 16 * tick


def test_without_standard_mode_the_same_measurement_finds_the_short_ones():
    """The measurement is not a formality: Raspberry Pi's driver as it is, at
    the same speed, is short in exactly the three places it gives ten ticks."""
    clk_hz = 40_000_000
    b = I2CBench(clkdiv=13)
    scl, sda = _three_transfers(b)
    times = bus_times(scl, sda, 1e9 / clk_hz)
    short = sorted(k for k, v in times.items() if v < STANDARD_MODE[k])
    assert short == ["START held before the clock falls", "clock high before a STOP",
                     "clock high before a repeated START"]


def test_a_register_is_read_after_a_repeated_start():
    b = I2CBench()
    b.slave.mem[0x20:0x23] = [0x11, 0x22, 0x33]
    assert b.master.write_read_blocking(ADDR, [0x20], 3) == [0x11, 0x22, 0x33]
    ev = b.events()
    assert ev[0] == "S" and ev[-1] == "P" and ev.count("P") == 1
    assert (ADDR << 1 | 1, True) in ev and (0x33, False) in ev
