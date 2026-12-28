"""An independent Serial Wire Debug peer and a pulled-up two-wire bus."""
import random

import pytest

from mimic.drivers.swd_target import SwdTarget
from mimic.sim import Sim


def bits(value, count):
    return [(value >> i) & 1 for i in range(count)]


def request(offset, read):
    body = [0, int(read), *bits(offset >> 2, 2)]
    return [1, *body, sum(body) & 1, 0, 1]


class Probe:
    def __init__(self, pad=4, idcode=0x0BC12477, jitter=False, spi=False):
        self.data = data = 1 << pad
        self.clk = 2 * data
        self.high, self.driven = 0, None
        self.rng = random.Random(7) if jitter else None
        self.sim = None

        def pins():
            if self.sim and self.sim.model.pads_oe & data:
                assert self.driven is None
                return self.high | (self.sim.model.pads_out & data)
            return self.high | (data if self.driven != 0 else 0)

        self.sim = Sim(pads=pins, spi=spi)
        self.target = SwdTarget(self.sim.host, pad, idcode)
        self.sim.run(12)

    def cycle(self, drive, expect=None):
        s = self.sim
        self.high, self.driven = 0, drive
        s.run(self.rng.randint(16, 48) if self.rng else 16)
        self.high = self.clk
        high = self.rng.randint(16, 48) if self.rng else 16
        s.run(high)
        oe = self.data if expect is not None else 0
        assert all(x == oe for x in s.oe[-(high + 4):]), (drive, expect, s.pc[-1], s.oe[-(high + 4):])
        if expect is not None:
            assert all(bool(x & self.data) == expect for x in s.out[-(high + 4):]), (expect, s.pc[-1])

    def send(self, seq):
        for b in seq:
            self.cycle(b)

    def receive(self, seq):
        for b in seq:
            self.cycle(None, b)

    def reset(self, length=50):
        self.send([1] * length + [0] * 2)

    def access(self, offset, read):
        self.send(request(offset, read))
        self.cycle(None)
        self.receive([1, 0, 0])

    def read(self, offset, value):
        self.access(offset, True)
        data = bits(value, 32)
        self.receive(data + [sum(data) & 1])
        self.cycle(None)

    def write(self, offset, value, bad=False):
        self.access(offset, False)
        self.cycle(None)
        data = bits(value, 32)
        self.send(data + [(sum(data) & 1) ^ bad])


def test_transactions():
    p = Probe()
    p.reset()
    p.read(0, 0x0BC12477)
    p.write(8, 0xC0FFEE42)
    p.write(4, 0x50000001)
    p.read(4, 0x50000001)
    p.read(8, 0xC0FFEE42)


def test_word_parity_and_variable_clock():
    p = Probe(0, 0x13572469, jitter=True)
    p.reset(71)
    p.read(0, 0x13572469)
    p.read(4, 0)
    p.write(8, 1)
    p.write(4, 0x12345678)
    p.write(4, 0x90ABCDEF, bad=True)
    p.write(8, 0, bad=True)
    p.read(8, 1)
    p.read(4, 0x12345678)
    # A 50-bit reset starting while idle looks like an invalid request
    # at first. Those first eight bits must still count towards the 50.
    p.reset()
    p.read(8, 1)
    p.target.stop()
    p.send([1] * 56 + [0] * 5 + request(0, True))
    for _ in range(10):
        p.cycle(None)


def test_no_drive_after_a_bad_header_until_line_reset():
    p = Probe()
    p.reset(49)
    p.send(request(0, True))
    for _ in range(8):
        p.cycle(None)
    for bad in [0x20, 0x40, 0x80, 0x22, 0x18]:
        p.reset()
        req = request(0, True)
        p.send([b ^ f for b, f in zip(req, bits(bad, 8))])
        for _ in range(8):
            p.cycle(None)
        p.send(request(0, True))
        for _ in range(8):
            p.cycle(None)
    p.reset()
    p.read(0, 0x0BC12477)


def test_initialise_over_spi():
    p = Probe(6, 0xABCDEF01, spi=True)
    p.reset()
    p.read(0, 0xABCDEF01)
    p.write(8, 0xDEADBEEF)
    p.read(8, 0xDEADBEEF)


@pytest.mark.usefixtures("pico_timing")
def test_unchanged_probe_on_a_second_chip():
    from test_third_party import third_party
    from util import start

    prog = third_party("debugprobe__probe.pio", "probe")
    dbit, clk = 1 << 4, 1 << 5
    board = Sim()
    target = SwdTarget(board.host, 4, idcode=0x71230401)
    wire = None

    def connect():
        if wire is None:
            return dbit
        a, b = wire.model, board.model
        assert not (a.pads_oe & b.pads_oe & dbit)
        owner = a if a.pads_oe & dbit else b if b.pads_oe & dbit else None
        line = dbit if owner is None else owner.pads_out & dbit
        board.pads_in = line | (a.pads_out & clk)
        board.run(1)
        return board.pads_in

    wire = Sim(pads=connect)
    start(wire, prog, pc=prog.public["get_next_cmd"], clkdiv_int_frac=(8,),
          sideset_pins=(5,), in_pins=(4,), out_pins=(4, 1), set_pins=(4, 1),
          out_shift=(True, False, 32), in_shift=(True, False, 32))

    def transfer(n, value=None, release=False):
        routine = "turnaround_cmd" if release else "read_cmd" if value is None else "write_cmd"
        control = (prog.public[routine] << 9) | ((routine == "write_cmd") << 8) | (n - 1)
        wire.host.put_blocking(0, control)
        if routine == "read_cmd":
            return wire.host.get_blocking(0) >> (32 - n)
        wire.host.put_blocking(0, value or 0)

    transfer(30, (1 << 30) - 1)
    transfer(20, (1 << 20) - 1)
    transfer(4, 0)
    for header, value in [(0xA5, 0x71230401), (0xA9, 0x87771234), (0x8D, 0x87771234)]:
        transfer(8, header)
        assert transfer(4) == 3         # pulled high for the turnaround, then OK
        parity = sum(bits(value, 32)) % 2
        if header & 4:
            assert transfer(32) == value
            assert transfer(1) == parity
            transfer(1, release=True)
        else:
            transfer(1, release=True)
            transfer(32, value)
            transfer(1, parity)
    wire.run(200)
    target.stop()


def test_reject_invalid_pads_and_id():
    s = Sim()
    for pad, code in [(-1, 0), (8, 1), (0, -1), (4, 1 << 32)]:
        with pytest.raises(ValueError):
            SwdTarget(s.host, pad, idcode=code)
    assert not s.out


def test_no_other_header_can_start_a_response():
    p = Probe(7)
    # All 128 possible bytes starting with a one. Five have a response.
    for byte in range(1, 256, 2):
        if byte in (0xA5, 0xA9, 0x8D, 0xB1, 0x95):
            continue
        p.reset()
        p.send(bits(byte, 8))
        for _ in range(5):
            p.cycle(None)
    p.reset()
    p.read(0, 0x0BC12477)
