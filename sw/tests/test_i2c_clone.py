"""Capture and clone (sw/examples/i2c_clone.pio, mimic/drivers/i2c_clone.py).

A controller made of software talks to a device made of software on two
wires with pull-ups. First the chip only listens, and what it reports is
compared with a decoder that sees the wires. Then the device is taken off
the wires, the chip is given the target programs and what it learned, and
the same controller does the same things again: it must get the same
bytes, and the wires must carry the same conversation.

The host reaches the chip through its SPI port at 8 clocks a bit, so the
time a host takes is in every test. Bit rates are for a 40 MHz clock:
half = 200 clocks is 100 kHz, half = 50 is 400 kHz."""
import pytest

from mimic.asm import assemble
from mimic.drivers.i2c_clone import I2CClone, I2CListener, Overrun, Transfer, learn, transfers
from mimic.peers import I2CController, I2CSlave, decode_i2c
from mimic.sim import Sim
from util import EXAMPLES

SDA, SCL = 0, 1
ADDR = 0x50
TARGET = assemble((EXAMPLES / "i2c_target.pio").read_text())
CLONE = assemble((EXAMPLES / "i2c_clone.pio").read_text())

# What "somebody's firmware" does with the device: reads an identity with a
# repeated START, reads a second block after a STOP, calls a device that is
# not there, writes a register and reads it back.
SCRIPT = [("w", ADDR, b"\x00", True), ("r", ADDR, 4),
          ("w", ADDR, b"\x10"), ("r", ADDR, 3),
          ("w", ADDR + 1, b"\x00"),
          ("w", ADDR, b"\x20\x77"), ("w", ADDR, b"\x20", True), ("r", ADDR, 1)]


def device():
    d = I2CSlave(ADDR)
    d.mem[0:4] = [0xDE, 0xAD, 0xBE, 0xEF]
    d.mem[0x10:0x13] = [1, 2, 3]
    return d


class Bus(Sim):
    """Two wires, each high unless somebody pulls it low: the chip's pads 0
    and 1, a controller once `go()` has been called, and a device if one is
    given."""

    def __init__(self, dev=None, spi=True):
        super().__init__(pads=self._pads, spi=spi)
        self.dev, self.ctl = dev, None
        self.scl, self.sda = [1], [1]
        self.chip_low = 0                     # clocks in which the chip pulled a wire low

    def go(self, script, half):
        self.ctl = I2CController(script, half=half)
        return self.ctl

    def _pads(self):
        m = self.model
        low = [(m.pads_oe >> p) & 1 and not (m.pads_out >> p) & 1 for p in (SDA, SCL)]
        self.chip_low += any(low)
        scl, sda = self.scl[-1], self.sda[-1]
        others = [x for x in (self.ctl, self.dev) if x is not None]
        for x in others:
            x.step(scl, sda)
        sda = int(not low[0] and all(x.sda_out for x in others))
        scl = int(not low[1] and all(x.scl_out for x in others))
        self.scl.append(scl)
        self.sda.append(sda)
        return (sda << SDA) | (scl << SCL)

    def events(self):
        return decode_i2c(self.scl, self.sda)


def listen(script=SCRIPT, half=200, dev=None, visit=None):
    """Phase one. Returns the bench, what the chip reported and what the controller got."""
    b = Bus(dev or device())
    lis = I2CListener(b.host, TARGET["i2c_watch"], CLONE["i2c_listen"], SDA)
    ctl = b.go(script, half)
    heard = []
    while not ctl.done:
        if visit:
            b.run(visit)
        heard += lis.read()
    return b, heard + lis.read(), ctl.results


def clone(answers, script=SCRIPT, half=200, visit=None, address=ADDR):
    """Phase two, with no device on the wires. Returns the bench, the clone and what the controller got."""
    b = Bus()
    c = I2CClone(b.host, TARGET, CLONE["i2c_answer_wait"], SDA, address, answers)
    ctl = b.go(script, half)
    while not ctl.done:
        if visit:
            b.run(visit)
        c.service()
    return b, c, ctl.results


@pytest.mark.parametrize("half", [200, 50])
def test_the_listener_reports_what_is_on_the_wires_and_drives_nothing(half):
    b, heard, got = listen(half=half)
    assert got == [1, b"\xde\xad\xbe\xef", 1, b"\x01\x02\x03", -1, 2, 1, b"\x77"]
    assert heard == [e for e in b.events() if e != "P"]
    assert heard[:9] == ["S", (0xA0, True), (0x00, True), "S", (0xA1, True),
                         (0xDE, True), (0xAD, True), (0xBE, True), (0xEF, False)]
    assert ("S", (0xA2, False)) == tuple(heard[17:19])                  # the device that is not there
    assert b.chip_low == 0 and not any(b.oe)


def test_what_was_heard_as_transfers_and_as_a_table():
    _, heard, _ = listen()
    ts = transfers(heard)
    assert ts[0] == Transfer(ADDR, False, True, [(0x00, True)])
    assert ts[1] == Transfer(ADDR, True, True, [(0xDE, True), (0xAD, True), (0xBE, True), (0xEF, False)])
    assert ts[4] == Transfer(ADDR + 1, False, False, [])
    assert learn(heard) == {ADDR: {b"\x00": b"\xde\xad\xbe\xef", b"\x10": b"\x01\x02\x03", b"\x20": b"\x77"}}
    assert learn(["S", (0xA1, True), (1, True), (2, False), "P", "S", (0xA1, True), (3, False), "P"]) \
        == {ADDR: {b"": b"\x01\x02\x03"}}                                # reads after one write are joined
    assert learn(["S", (0xA0, True), (9, True), "S", (0xA1, True), (1, False),
                  "S", (0xA0, True), (9, True), "S", (0xA1, True), (2, False)]) == {ADDR: {b"\x09": b"\x02"}}


def test_a_host_that_does_not_fetch_is_told_that_bytes_were_lost():
    b = Bus(device())
    lis = I2CListener(b.host, TARGET["i2c_watch"], CLONE["i2c_listen"], SDA)
    ctl = b.go(SCRIPT, 200)
    while not ctl.done:
        b.run(1000)                                                      # the host is busy elsewhere
    with pytest.raises(Overrun):
        lis.read()
    with pytest.raises(Overrun):
        listen(half=20)                                                  # 1 MHz: too fast to fetch over SPI at 5 MHz


@pytest.mark.parametrize("half", [200, 50])
def test_the_clone_gives_the_same_answers_and_the_wires_carry_the_same(half):
    first, heard, original = listen(half=half)
    second, c, cloned = clone(learn(heard)[ADDR], half=half)
    assert cloned == original == [1, b"\xde\xad\xbe\xef", 1, b"\x01\x02\x03", -1, 2, 1, b"\x77"]
    assert second.events() == first.events()                             # every START, byte, acknowledgement and STOP
    assert c.log == [b"\x00", b"\x10", b"\x20\x77", b"\x20"]             # what was written to it


def test_one_chip_does_both_one_after_the_other():
    """Not two benches: the chip that listened is given the other programs."""
    b = Bus(device())
    lis = I2CListener(b.host, TARGET["i2c_watch"], CLONE["i2c_listen"], SDA)
    ctl = b.go(SCRIPT, 200)
    heard = []
    while not ctl.done:
        heard += lis.read()
    original = ctl.results
    b.dev = None                                                         # the device is unplugged
    b.host.clear()
    c = I2CClone(b.host, TARGET, CLONE["i2c_answer_wait"], SDA, ADDR, learn(heard)[ADDR])
    ctl = b.go(SCRIPT, 200)
    while not ctl.done:
        c.service()
    assert ctl.results == original


def test_a_slow_host_makes_a_slow_device_not_a_wrong_one():
    """The chip holds the clock until the host has given the byte, so a
    read is right however seldom the host comes by: here every half
    millisecond, fifty bit times."""
    script = SCRIPT[:4]
    _, heard, original = listen(script=script)
    quick, _, _ = clone(learn(heard)[ADDR], script=script)
    slow, _, cloned = clone(learn(heard)[ADDR], script=script, visit=20_000)
    assert cloned == original == [1, b"\xde\xad\xbe\xef", 1, b"\x01\x02\x03"]
    assert slow.events() == quick.events()
    assert len(slow.scl) > 2 * len(quick.scl)


def test_how_often_the_host_must_come_by_for_writes():
    """Two writes one after the other (a register is set, then its address
    is given again for the read). If the host comes by between them, the
    clone answers. If it stays away through both, it finds three written
    bytes and a flag that says a write has ended, takes them for one write,
    and has no answer: the limit the driver's description gives."""
    _, heard, _ = listen()
    answers = learn(heard)[ADDR]
    script = [("w", ADDR, b"\x20\x77"), ("w", ADDR, b"\x20", True), ("r", ADDR, 1)]
    assert clone(answers, script=script, visit=2_000)[2] == [2, 1, b"\x77"]

    b = Bus()
    c = I2CClone(b.host, TARGET, CLONE["i2c_answer_wait"], SDA, ADDR, answers)
    ctl = b.go(script, 200)
    b.run(32_000)                                                        # both writes pass; the read is being held
    assert ctl.results == [2, 1] and not any(b.scl[-2000:])              # (the clock has been low for 50 us)
    while not ctl.done:
        c.service()
    assert c.log == [b"\x20\x77\x20"] and ctl.results[2] == b"\xff"


def test_what_the_clone_does_not_know():
    _, heard, _ = listen()
    answers = learn(heard)[ADDR]
    script = [("w", ADDR, b"\x30", True), ("r", ADDR, 2),                # a register the listener never saw read
              ("w", ADDR, b"\x10", True), ("r", ADDR, 5),                # further than it saw
              ("r", ADDR ^ 0x08, 1),                                     # another address
              ("w", ADDR, b"\x20\x99"), ("w", ADDR, b"\x20", True), ("r", ADDR, 1)]   # a value written anew
    _, c, got = clone(answers, script=script)
    assert got == [1, b"\xff\xff", 1, b"\x01\x02\x03\xff\xff", None, 2, 1, b"\x77"]
    assert c.log[-2] == b"\x20\x99"                                      # taken and kept; the answer stays as it was heard


def test_reads_one_after_another_continue_as_the_device_did():
    """A memory read in pieces with no address in between."""
    script = [("w", ADDR, b"\x00"), ("r", ADDR, 2), ("r", ADDR, 2), ("w", ADDR, b"\x10"), ("r", ADDR, 1), ("r", ADDR, 2)]
    _, heard, original = listen(script=script)
    assert original == [1, b"\xde\xad", b"\xbe\xef", 1, b"\x01", b"\x02\x03"]
    _, _, cloned = clone(learn(heard)[ADDR], script=script)
    assert cloned == original


def test_a_bit_from_the_clone_is_on_the_wire_before_the_clock_rises():
    """The standard asks that SDA be steady 250 ns before SCL rises: 10
    clocks at 40 MHz. The program leaves 16 between a bit and letting the
    clock go."""
    _, heard, _ = listen()
    b, _, _ = clone(learn(heard)[ADDR])
    last_change, least = 0, None
    for i in range(1, len(b.scl)):
        if b.sda[i] != b.sda[i - 1]:
            last_change = i
        if b.scl[i] and not b.scl[i - 1]:
            least = i - last_change if least is None else min(least, i - last_change)
    assert least >= 10, least


def test_program_sizes():
    assert len(CLONE["i2c_listen"].instructions) == 10
    assert len(CLONE["i2c_answer_wait"].instructions) == 13
