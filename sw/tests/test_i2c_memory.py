"""Two chips on the same I2C wires, with only the controller's host active."""
import pytest

from mimic.drivers.i2c import I2CMaster
from mimic.drivers.i2c_memory import I2CMemory, programs
from mimic.peers import decode_i2c
from mimic.sim import Sim
from util import official

ADDR = 0x50


class Wires:
    def __init__(self, sda=0):
        self.sda = sda
        self.data, self.clk = [], []
        self.target = Sim()
        self.target.pads_in = 3 << sda
        self.controller = Sim()
        self.ram = I2CMemory(self.target.host, sda, ADDR, bytes(range(256)))
        self.master = I2CMaster(self.controller.host, 0, official("i2c/i2c.pio", "i2c"),
                                official("i2c/i2c.pio", "set_scl_sda"), 0, clkdiv=3.125,
                                watchdog_log2=12)
        self.controller.model_bus.pads = self.pads
        self.controller.run(100)

    def pads(self):
        dev, ctl = self.target.model, self.controller.model
        # Only SDA may be driven by the target and only low.
        assert dev.pads_oe in (0, 1 << self.sda)
        assert dev.pads_out & dev.pads_oe == 0
        levels = ~(ctl.pads_oe | dev.pads_oe >> self.sda) & 3
        self.data.append(levels & 1)
        self.clk.append(levels >> 1)
        self.target.pads_in = levels << self.sda
        self.target.run(1)
        return levels


@pytest.mark.usefixtures("pico_timing")
def test_long_write_and_sequential_read_across_the_end():
    w = Wires(6)
    payload = bytes((i * 39 + 37) & 255 for i in range(35))
    assert w.master.write_blocking(ADDR, bytes([241]) + payload) == 0
    got = w.master.write_read_blocking(ADDR, b"\xf0", len(payload) + 2)
    assert bytes(got) == b"\xf0" + payload + b"\x14"
    # NACK does not rewind the pointer.
    assert bytes(w.master.read_blocking(ADDR, 3)) == bytes([21, 22, 23])
    w.controller.run(100)
    w.ram.stop()
    assert w.ram.image() == payload[15:] + bytes(range(20, 241)) + payload[:15]


@pytest.mark.usefixtures("pico_timing")
def test_repeated_start_and_pointer_only_write():
    w = Wires()
    assert w.master.write_blocking(ADDR, b"\x83\xa1\x5c") == 0
    assert w.master.write_read_blocking(ADDR, b"\x83", 2) == [0xA1, 0x5C]
    w.controller.run(100)
    wr, rd = ADDR << 1, (ADDR << 1) | 1
    assert decode_i2c(w.clk, w.data) == [
        "S", (wr, True), (0x83, True), (0xA1, True), (0x5C, True), "P",
        "S", (wr, True), (0x83, True), "S", (rd, True), (0xA1, True), (0x5C, False), "P"]
    assert w.master.write_blocking(ADDR, b"\x83") == 0
    assert w.master.read_blocking(ADDR, 2) == [0xA1, 0x5C]


@pytest.mark.usefixtures("pico_timing")
def test_unaddressed_and_empty_writes_do_not_advance_or_consume_bytes():
    w = Wires(2)
    assert w.master.read_blocking(ADDR, 1) == [0]
    assert w.master.write_blocking(ADDR, b"") == 0
    assert w.master.write_blocking(ADDR ^ 1, b"\x01\x08") < 0
    w.master.resume_after_error()
    assert w.master.read_blocking(ADDR, 2) == [1, 2]
    assert w.ram.image() == bytes(range(256))


def test_program_limit_and_bad_settings():
    p = programs()
    assert [len(p[n].instructions) for n in ("ram_start", "ram_address", "ram_clock", "ram_data")] == [6, 24, 23, 32]
    sim = Sim()
    for pin, address, length in [(7, ADDR, 256), (0, 128, 256), (2, ADDR, 255)]:
        with pytest.raises(ValueError):
            I2CMemory(sim.host, pin, address, bytes(length))
    assert not sim.model.sm_enable
