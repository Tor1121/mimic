"""The chip as an I2C target (sw/examples/i2c_target.pio) on three machines,
and on the fourth the controller: Raspberry Pi's own i2c.pio, unmodified,
driven as its C driver drives it. Between them two wires with pull-ups and
nothing else. Every transfer is also decoded from the wires by a decoder
that knows only I2C."""
import pytest

from mimic.asm import assemble
from mimic.drivers.i2c import I2CMaster
from mimic.drivers.i2c_target import I2CTarget
from mimic.peers import decode_i2c
from util import EXAMPLES, Bench, official

pytestmark = pytest.mark.usefixtures("pico_timing")

T_SDA, T_SCL = 0, 1                      # the target's pads
C_SDA, C_SCL = 4, 5                      # the controller's
ADDR = 0x3A
PROGS = assemble((EXAMPLES / "i2c_target.pio").read_text())


class Wires(Bench):
    """Two wires. Each is high unless a pad pulls it low."""

    def __init__(self, clkdiv=2, address=ADDR, stretch=False):
        super().__init__(pads=self._pads)
        self.scl, self.sda = [], []
        self.target = I2CTarget(self.host, PROGS, T_SDA, address, stretch=stretch)
        self.master = I2CMaster(self.host, 3, official("i2c/i2c.pio", "i2c"),
                                official("i2c/i2c.pio", "set_scl_sda"), C_SDA, clkdiv=clkdiv)

    def _pads(self):
        m = self.model
        out, oe = m.pads_out, m.pads_oe

        def wire(*pads):
            return int(all((out >> p) & 1 or not (oe >> p) & 1 for p in pads))
        sda, scl = wire(T_SDA, C_SDA), wire(T_SCL, C_SCL)
        self.scl.append(scl)
        self.sda.append(sda)
        return (sda << T_SDA) | (scl << T_SCL) | (sda << C_SDA) | (scl << C_SCL)

    def events(self):
        ev = decode_i2c(self.scl, self.sda)
        self.scl, self.sda = self.scl[-1:], self.sda[-1:]
        return ev


def test_bytes_written_to_us():
    b = Wires()
    assert b.master.write_blocking(ADDR, b"\x12\x00\xff\xa5") == 0
    b.run(200)
    assert b.target.received() == b"\x12\x00\xff\xa5"
    assert b.target.stopped() and not b.target.stopped()


def test_bytes_read_from_us():
    b = Wires()
    b.target.queue(b"\x81\x7e\x00")
    assert bytes(b.master.read_blocking(ADDR, 3)) == b"\x81\x7e\x00"
    b.run(200)
    assert b.target.received() == b""


def test_what_the_wires_carried():
    b = Wires()
    b.target.queue(b"\x5a")
    b.master.write_blocking(ADDR, b"\x10\x20")
    b.master.read_blocking(ADDR, 1)
    b.run(200)
    ev = b.events()
    w, r = ADDR << 1, (ADDR << 1) | 1
    assert ev == ["S", (w, True), (0x10, True), (0x20, True), "P",
                  "S", (r, True), (0x5A, False), "P"], ev


def test_nothing_queued_reads_as_ones():
    b = Wires()
    assert bytes(b.master.read_blocking(ADDR, 2)) == b"\xff\xff"
    b.target.queue(b"\x33")
    assert bytes(b.master.read_blocking(ADDR, 2)) == b"\x33\xff"


def test_another_address_is_left_alone():
    b = Wires()
    for other in (ADDR ^ 1, ADDR ^ 0x40, 0x00, 0x7F):
        assert b.master.write_blocking(other, b"\x55") < 0             # nobody acknowledges
        b.master.resume_after_error()
    b.run(200)
    assert b.target.received() == b""
    assert b.master.write_blocking(ADDR, b"\x66") == 0                 # and we are still there
    b.run(200)
    assert b.target.received() == b"\x66"


def test_transfers_one_after_the_other():
    b = Wires()
    for k in range(6):
        out, back = bytes([k, 0xF0 | k, 0x55 ^ k]), bytes([0xC0 + k, k])
        b.target.queue(back)
        assert b.master.write_blocking(ADDR, out) == 0
        assert bytes(b.master.read_blocking(ADDR, 2)) == back
        b.run(100)
        assert b.target.received() == out, k


@pytest.mark.parametrize("address", [0x08, 0x3A, 0x55, 0x77])
def test_any_address(address):
    b = Wires(address=address)
    b.target.queue(b"\x99")
    assert b.master.write_blocking(address, b"\x01\x02") == 0
    assert bytes(b.master.read_blocking(address, 1)) == b"\x99"
    b.run(100)
    assert b.target.received() == b"\x01\x02"


@pytest.mark.parametrize("clkdiv", [2, 3, 8])
def test_clock_rates(clkdiv):
    """The controller's bit is 32 of its ticks, half of them with SCL low.
    The target needs SCL low for 16 chip clocks to get its ACK out (twelve
    instructions lie between the last bit of the address and the ACK), so
    64 clocks a bit works and 32 does not. I2C's fast mode asks for 1.3
    microseconds of SCL low, which is 31 clocks at 24 MHz."""
    b = Wires(clkdiv=clkdiv)
    b.target.queue(b"\xa5\x5a")
    assert b.master.write_blocking(ADDR, b"\x0f\xf0\x3c") == 0
    assert bytes(b.master.read_blocking(ADDR, 2)) == b"\xa5\x5a"
    b.run(100 * clkdiv)
    assert b.target.received() == b"\x0f\xf0\x3c"


def test_write_then_read_without_a_stop_between():
    """The usual way to read a register: write its number, then a START
    without a STOP before it, then read. The second START comes in the
    middle of what the target takes for a byte, and it must begin again
    there."""
    from mimic.drivers.i2c import FINAL_LSB, NAK_LSB
    b = Wires()
    m = b.master
    b.target.queue(b"\xbe\xef")
    m.start()
    m.rx_enable(False)
    m.put16((ADDR << 2) | 1)
    m.put16((0x07 << 1) | 1)                           # the register number
    m.wait_idle()
    m.repstart()
    m.rx_enable(True)
    m.put16((ADDR << 2) | 3)
    m.put16(0xFF << 1)
    m.put16((0xFF << 1) | (1 << FINAL_LSB) | (1 << NAK_LSB))
    assert m._finish() == 0
    b.run(200)
    got = []
    while not b.host.rx_empty(3):
        got.append(m.get())
    assert bytes(got[-2:]) == b"\xbe\xef", got
    assert b.target.received() == b"\x07"
    w, r = ADDR << 1, (ADDR << 1) | 1
    assert b.events() == ["S", (w, True), (0x07, True), "S", (r, True), (0xBE, True), (0xEF, False), "P"]


def test_a_stop_is_reported_once_per_transfer():
    b = Wires()
    assert not b.target.stopped()
    b.master.write_blocking(ADDR, b"\x01")
    b.run(100)
    assert b.target.stopped() and not b.target.stopped()
    b.target.queue(b"\x44")
    b.master.read_blocking(ADDR, 1)
    b.run(100)
    assert b.target.stopped() and not b.target.stopped()


def test_more_bytes_than_the_fifo_holds():
    """Four bytes fit the RX FIFO. A fifth is acknowledged all the same and
    lost; the host has to read in time. Documented, not hidden."""
    b = Wires()
    assert b.master.write_blocking(ADDR, bytes(range(1, 7))) == 0
    b.run(200)
    assert b.target.received() == bytes([1, 2, 3, 4])


@pytest.mark.parametrize("clkdiv", [1, 2, 4, 13])
def test_full_queue_holds_the_ack_for_the_host(clkdiv):
    b = Wires(clkdiv, stretch=True)
    m = b.master
    m.start()
    m.rx_enable(False)
    m.put16((ADDR << 2) | 1)
    sent = bytes([0, 0x55, 0xAA, 0xFF, 0x81, 0xFF, 0, 0xAB, 0x54, 0, 0xEE])
    got = b""
    for i, byte in enumerate(sent):
        m.put16((byte << 1) | 1)
        if i in (4, 9):
            b.run(1800 * clkdiv + 1000)
            assert not any(b.scl[-1000:])
            assert b.model.pads_oe & (1 << T_SCL)
            assert not b.model.pads_out & (1 << T_SCL)
            got += b.target.received()
        else:
            m.wait_idle(timeout=20000)
    assert m._finish() == 0
    b.run(100)
    assert got + b.target.received() == sent
    assert b.events() == ["S", (ADDR << 1, True)] + [(v, True) for v in sent] + ["P"]
    assert b.target.stopped()


@pytest.mark.parametrize("clkdiv", [1, 2, 4, 13])
def test_answer_can_depend_on_a_write_and_the_host_can_be_late(clkdiv):
    from mimic.drivers.i2c import FINAL_LSB, NAK_LSB
    b = Wires(clkdiv, stretch=True)
    m = b.master
    m.start()
    m.rx_enable(False)
    m.put16((ADDR << 2) | 1)
    m.put16((0x23 << 1) | 1)
    m.wait_idle()
    m.repstart()
    m.rx_enable(True)
    m.put16((ADDR << 2) | 3)
    m.put16(0xFF << 1)
    m.put16((0xFF << 1) | (1 << FINAL_LSB) | (1 << NAK_LSB))
    for value in (0x5A, 0xAA):
        b.run(1200 * clkdiv + 2000)
        assert not any(b.scl[-2000:])
        assert b.model.pads_oe & (1 << T_SCL)
        if value == 0x5A:
            assert b.target.received() == bytes([0x23])
        b.target.queue([value])
    assert m._finish() == 0
    b.run(200)
    data = []
    while not b.host.rx_empty(3):
        data.append(m.get())
    assert data[-2:] == [0x5A, 0xAA]
    assert b.events() == ["S", (ADDR << 1, True), (0x23, True), "S",
                          ((ADDR << 1) | 1, True), (0x5A, True), (0xAA, False), "P"]
    assert not b.model.pads_oe & (1 << T_SCL)
    assert b.target.stopped()


def test_no_clock_spikes_when_the_controller_runs_at_divider_one():
    from itertools import groupby
    for address in (0x08, 0x09, 0x2A, 0x55, 0x76, 0x77):
        b = Wires(1, address, stretch=True)
        b.target.queue([0, 255])
        assert b.master.write_blocking(address, bytes([255, 0])) == 0
        assert bytes(b.master.read_blocking(address, 2)) == bytes([0, 255])
        assert b.target.received() == bytes([255, 0])
        widths = [(level, len(list(bits))) for level, bits in groupby(b.scl)]
        # 27 whole clocks per transfer. No extra edge at the handover.
        assert sum(not high for high, _ in widths) == 2 * (27 + 1)
        # The controller gives a stretched ACK eight high ticks after
        # its WAIT sees SCL high. Elsewhere even the gap between bytes
        # has at least fifteen ticks per phase.
        assert all(n >= 15 for high, n in widths if not high)
        for slot, (_, n) in enumerate(widths[2::2], 1):
            assert n >= (8 if slot % 28 in (9, 18, 27) else 15)


def test_an_unaddressed_target_does_not_stretch():
    b = Wires(1, stretch=True)
    assert b.master.write_blocking(ADDR ^ 1, b"x") < 0
    b.master.resume_after_error()
    b.run(200)
    assert not b.model.pads_oe & (1 << T_SCL)
    assert b.target.received() == b""
