"""The chip as an SPI target (sw/examples/spi_target.pio): a modelled
controller drives chip select, clock and MOSI and reads MISO."""
import pytest

from mimic.asm import assemble
from mimic.drivers.spi_target import SpiTarget
from util import EXAMPLES, Bench

MOSI, SCK, CS, MISO = 0, 1, 2, 3
PROG = assemble((EXAMPLES / "spi_target.pio").read_text())["spi_target"]


class Controller:
    """SPI mode 0 from the definition: data changes while the clock is low
    and is taken when it rises; chip select low around a transfer."""

    def __init__(self, b, half=6):
        self.b, self.half = b, half
        self.pads = 1 << CS
        self.miso_driven = []            # was MISO driven, at every bit taken

    def _set(self, pin, level):
        self.pads = (self.pads & ~(1 << pin)) | (level << pin)

    def miso(self):
        m = self.b.model
        driven = (m.pads_oe >> MISO) & 1
        return (m.pads_out >> MISO) & 1 if driven else None

    def select(self, on=True, wait=None):
        """Chip select low, or high again; then a rest. After a transfer the
        rest is at least 30 clocks: the target looks at chip select every 21
        when the clock stands still."""
        self._set(CS, 0 if on else 1)
        self.b.run(max(self.half * 3, 18 if on else 30) if wait is None else wait)

    def bits(self, value, n=8, pause_low=0, pause_high=0):
        got = 0
        for k in range(n - 1, -1, -1):
            self._set(MOSI, (value >> k) & 1)
            self.b.run(self.half + pause_low)
            self._set(SCK, 1)
            self.b.run(1)                # (the chip's bit was there well before the edge)
            level = self.miso()
            self.miso_driven.append(level is not None)
            got = (got << 1) | (level or 0)
            self.b.run(self.half - 1 + pause_high)
            self._set(SCK, 0)
        return got

    def transfer(self, data, **how):
        self.select()
        got = bytes(self.bits(b, **how) for b in data)
        self.select(False)
        return got


def bench(half=6, **how):
    b = Bench(pads=lambda: c.pads)
    c = Controller(b, half)
    t = SpiTarget(b.host, 0, PROG, MOSI, MISO, **how)
    b.run(20)
    return b, c, t


def test_bytes_both_ways():
    b, c, t = bench()
    t.queue(b"\x81\x00\xff\x5a")
    assert c.transfer(b"\x12\x34\xab\xcd") == b"\x81\x00\xff\x5a"
    assert t.received() == b"\x12\x34\xab\xcd"
    assert all(c.miso_driven)


def test_transfers_one_after_the_other():
    b, c, t = bench()
    for k in range(6):
        out, back = bytes([k, 255 - k, 0x80 | k]), bytes([3 * k, 7 * k + 1, 0xF0 ^ k])
        t.queue(back)
        assert c.transfer(out) == back, k
        assert t.received() == out, k


def test_nothing_queued_is_answered_with_ones():
    b, c, t = bench()
    assert c.transfer(b"\x01\x02") == b"\xff\xff"
    t.queue(b"\x42")
    assert c.transfer(b"\x03\x04") == b"\x42\xff"
    assert t.received() == b"\x01\x02\x03\x04"


def test_miso_is_let_go_while_chip_select_is_high():
    b, c, t = bench()
    assert c.miso() is None
    c.select()
    assert c.miso() is not None
    c.bits(0x55)
    c.select(False, wait=30)
    assert c.miso() is None


def test_chip_select_must_rest_for_the_watchdogs_time():
    """About two dozen clocks, with the default setting: after that the
    next transfer starts afresh, with what the host queued meanwhile."""
    for rest in (24, 26, 40, 200):
        b, c, t = bench()
        assert c.transfer(b"\x01") == b"\xff"
        c.select(False, wait=rest)
        t.queue(b"\x5a")
        assert c.transfer(b"\x02") == b"\x5a", rest


def test_a_controller_that_pauses_loses_nothing():
    """Longer than the watchdog's time, with the clock low and with it high,
    in the middle of bytes: the watchdog looks at chip select, finds it low,
    and the transfer goes on where it was."""
    b, c, t = bench(quiet_log2=6)
    t.queue(b"\xa5\x3c\x0f")
    c.select()
    got = [c.bits(0x96 >> 4, n=4, pause_low=300), c.bits(0x96 & 15, n=4, pause_high=300),
           c.bits(0x11, pause_low=150, pause_high=150), c.bits(0x22)]
    c.select(False)
    assert bytes([got[0] << 4 | got[1], got[2], got[3]]) == b"\xa5\x3c\x0f"
    assert t.received() == b"\x96\x11\x22"


@pytest.mark.parametrize("cut", [1, 3, 7])
def test_a_transfer_cut_short_does_not_shift_the_next(cut):
    """Chip select goes high after some bits of a byte. That byte is
    forgotten, in both directions, and the next transfer starts on a byte."""
    b, c, t = bench(quiet_log2=6)
    t.queue(b"\x71\x72")
    c.select()
    assert c.bits(0xEE) == 0x71
    c.bits(0x5, n=cut)                                  # part of a second byte ...
    c.select(False, wait=200)                           # ... and the controller gives up
    assert t.received() == b"\xee"
    t.queue(b"\x99")
    assert c.transfer(b"\x44\x45") == b"\x99\xff"
    assert t.received() == b"\x44\x45"


@pytest.mark.parametrize("half", [6, 7, 8, 9, 10, 11, 13, 16, 17, 20, 21, 40, 41, 100])
def test_clock_rates(half):
    """Down to twelve chip clocks per SPI clock (faster, the first bit of a
    byte is late: eight instructions lie between the last clock edge of one
    byte and the first bit of the next). And at every slower rate, in step
    with the watchdog or not: its first version lost a clock edge when the
    watchdog fired just before it."""
    b, c, t = bench(half=half)
    t.queue(b"\xc3\x18")
    assert c.transfer(b"\x0f\xf0") == b"\xc3\x18"
    assert t.received() == b"\x0f\xf0"


def test_the_chip_talks_to_itself():
    """Controller and target on one chip: machine 1 runs the two-instruction
    controller of sw/examples/spi_mode0.pio, machine 0 the target, and the
    chip's own loopback is the four wires. No model of anything outside."""
    from mimic import regs as R
    from mimic.host import SMConfig
    from util import example
    b = Bench()
    b.bus.write(R.SYSCFG, 1)                            # every pad reads what the chip drives
    t = SpiTarget(b.host, 0, PROG, MOSI, MISO)
    ctl = example("spi_mode0")
    b.host.load_program(ctl, 1)
    c = SMConfig.for_program(ctl)
    c.set_out_shift(False, True, 8).set_in_shift(False, True, 8)
    c.set_out_pins(MOSI, 1).set_in_pins(MISO).set_sideset_pins(SCK).set_set_pins(CS, 1)
    c.set_clkdiv_int_frac(4)                            # a tick is four clocks: sixteen clocks per SPI clock
    b.host.sm_init(1, c)
    b.host.sm_set_pins(1, 1 << CS, 1 << CS)             # chip select high ...
    b.host.sm_set_pindirs(1, (1 << MOSI) | (1 << SCK) | (1 << CS), (1 << MOSI) | (1 << SCK) | (1 << CS))
    b.host.set_enabled(0b11)
    b.run(40)
    for k in range(4):
        out, back = bytes([0x30 + k, 0xC5 ^ k, k]), bytes([0x0F | k << 4, 0x80 + k, 0x7E - k])
        t.queue(back)
        b.host.sm_set_pins(1, 0, 1 << CS)               # ... low for a transfer
        b.run(40)
        got = bytearray()
        for byte in out:
            b.host.put_blocking(1, byte << 24)
            got.append(b.host.get_blocking(1) & 0xFF)
        b.host.sm_set_pins(1, 1 << CS, 1 << CS)
        b.run(40)
        assert bytes(got) == back and t.received() == out, k


def test_chip_select_falls_as_the_watchdog_fires():
    """The watchdog fires while the machine waits for chip select, in the
    clock in which chip select falls. Its first version took that for a
    transfer in progress and went on with the byte that had been cut short.
    Every moment of chip select against the watchdog is tried."""
    for shift in range(70):
        b, c, t = bench(quiet_log2=4)
        t.queue(b"\x71\x72")
        c.select()
        assert c.bits(0xEE) == 0x71
        c.bits(0x5, n=3)
        c.select(False, wait=100 + shift)
        assert t.received() == b"\xee"
        t.queue(b"\x99")
        assert c.transfer(b"\x44\x45") == b"\x99\xff", shift
        assert t.received() == b"\x44\x45", shift
