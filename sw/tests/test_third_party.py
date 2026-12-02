"""PIO programs written by other people, run against a model of their protocol.

The programs come from tools/fetch_third_party.sh (pinned commits); set
PIO_THIRD_PARTY to the directory it filled. Skipped if it is not set.
"""
import os
import pathlib

import pytest

from mimic.asm import assemble

from util import Bench, start

THIRD = os.environ.get("PIO_THIRD_PARTY")


def third_party(file, name):
    if not THIRD:
        pytest.skip("PIO_THIRD_PARTY not set")
    return assemble((pathlib.Path(THIRD) / file).read_text())[name]


def parity(v):
    return bin(v).count("1") & 1


class SwdTarget:
    """A Serial Wire Debug target, at the level of the wire protocol: line
    reset, 8-bit requests with parity, turnaround, ACK, 32 data bits and
    parity in either direction. Its four debug-port registers are plain
    read/write words, except address 0, which reads as an ID code."""
    IDCODE = 0x0BC12477

    def __init__(self):
        self.reg = [0, 0, 0, 0]
        self.ones = 0
        self.state = "locked"          # until a line reset
        self.bits = []
        self.out = []                  # bits still to drive, the current one first
        self.driving = None
        self.prev_clk = 0
        self.log = []

    def step(self, clk, host_bit):
        """One clock of the chip. `host_bit` is what the host drives on SWDIO,
        or None when it has released the line. Returns the bit the target
        drives, or None."""
        if clk and not self.prev_clk:
            self.edge(1 if host_bit is None else host_bit, host_bit is not None)
        self.prev_clk = clk
        return self.driving

    def edge(self, bit, host_driving):
        self.ones = self.ones + 1 if (bit and host_driving) else 0
        if self.ones >= 50:                                 # line reset
            self.state, self.bits, self.out, self.driving = "idle", [], [], None
            return
        if self.state == "idle":
            if bit and host_driving:
                self.state, self.bits = "request", [1]
        elif self.state == "request":
            self.bits.append(bit)
            if len(self.bits) == 8:
                start_, apndp, rnw, a2, a3, par, stop, park = self.bits
                if par != (apndp ^ rnw ^ a2 ^ a3) or stop or not park:
                    self.state = "locked"                   # protocol error: no reply
                    self.log.append("bad request")
                    return
                self.rnw, self.addr = rnw, a2 | a3 << 1
                self.state = "turn1"
        elif self.state == "turn1":                         # the host has let go
            ack = [1, 0, 0]                                 # OK, least significant bit first
            if self.rnw:
                value = self.IDCODE if self.addr == 0 else self.reg[self.addr]
                data = [(value >> i) & 1 for i in range(32)]
                self.out = ack + data + [parity(value)]
                self.log.append(("read", self.addr, value))
            else:
                self.out = ack
            self.driving = self.out.pop(0)
            self.state = "reply"
        elif self.state == "reply":
            if self.out:
                self.driving = self.out.pop(0)
            else:
                self.driving = None                         # let go of the line
                self.state, self.bits = ("idle", []) if self.rnw else ("turn2", [])
        elif self.state == "turn2":                         # turnaround before write data
            self.state = "data"
        elif self.state == "data":
            self.bits.append(bit)
            if len(self.bits) == 33:
                value = sum(b << i for i, b in enumerate(self.bits[:32]))
                if self.bits[32] == parity(value):
                    self.reg[self.addr] = value
                    self.log.append(("write", self.addr, value))
                else:
                    self.log.append("bad data parity")
                self.state = "idle"


def test_debug_probe_swd_reads_and_writes_a_target():
    """probe.pio of the Raspberry Pi Debug Probe: every TX FIFO word is a
    command (bit count, pin direction, routine address, taken with OUT PC)
    or data. Driven here as probe.c drives it, against a model of an SWD
    target on a pulled-up line."""
    swclk, swdio = 5, 4
    target = SwdTarget()

    def pads():
        if not b.out:
            return 1 << swdio
        host_drives = (b.oe[-1] >> swdio) & 1
        host_bit = (b.out[-1] >> swdio) & 1 if host_drives else None
        t = target.step((b.out[-1] >> swclk) & 1, host_bit)
        line = host_bit if host_drives else (1 if t is None else t)
        return line << swdio

    b = Bench(pads=pads)
    prog = third_party("debugprobe__probe.pio", "probe")
    b.host.sm_set_pins(0, 1 << swdio, 1 << swdio)
    b.host.sm_set_pindirs(0, 1 << swdio, 1 << swdio)
    start(b, prog, sm=0, pc=prog.public["get_next_cmd"], sideset_pins=(swclk,),
          out_pins=(swdio, 1), set_pins=(swdio, 1), in_pins=(swdio,),
          out_shift=(True, False, 32), in_shift=(True, False, 32), clkdiv_int_frac=(2,))

    def command(bit_count, out_en, routine):                # fmt_probe_command() of probe.c
        return (bit_count - 1) & 0xFF | out_en << 8 | prog.public[routine] << 9

    def write_bits(n, data):
        b.host.put_blocking(0, command(n, 1, "write_cmd"))
        b.host.put_blocking(0, data)

    def read_bits(n):
        b.host.put_blocking(0, command(n, 0, "read_cmd"))
        value = b.host.get_blocking(0)
        return value >> (32 - n) if n < 32 else value

    def turnaround():
        b.host.put_blocking(0, command(1, 0, "turnaround_cmd"))
        b.host.put_blocking(0, 0)

    def request(ap, read, addr):
        a2, a3 = addr & 1, addr >> 1 & 1
        return 1 | ap << 1 | read << 2 | a2 << 3 | a3 << 4 | (ap ^ read ^ a2 ^ a3) << 5 | 1 << 7

    def swd_read(addr, req=None):
        write_bits(8, request(0, 1, addr) if req is None else req)
        ack = read_bits(4) >> 1                             # one turnaround clock, three ACK bits
        if ack != 1:
            return ack, None
        data, par = read_bits(32), read_bits(1)
        turnaround()
        assert par == parity(data)
        return ack, data

    def swd_write(addr, value):
        write_bits(8, request(0, 0, addr))
        ack = read_bits(4) >> 1
        turnaround()
        write_bits(32, value)
        write_bits(1, parity(value))
        return ack

    def line_reset():
        write_bits(32, 0xFFFFFFFF)
        write_bits(24, 0xFFFFFF)
        write_bits(8, 0)                                    # idle clocks

    line_reset()
    assert swd_read(0) == (1, SwdTarget.IDCODE)
    assert swd_write(2, 0xC0FFEE42) == 1
    assert swd_write(1, 0x50000001) == 1
    write_bits(8, 0)
    assert swd_read(2) == (1, 0xC0FFEE42)
    assert swd_read(1) == (1, 0x50000001)
    # a request with wrong parity gets no answer: the pulled-up line reads 111
    assert swd_read(0, req=request(0, 1, 0) ^ 0x20) == (7, None)
    line_reset()
    assert swd_read(0) == (1, SwdTarget.IDCODE)
    assert ("write", 2, 0xC0FFEE42) in target.log and "bad request" in target.log
