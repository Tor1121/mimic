# SPDX-License-Identifier: Apache-2.0
"""Whole-chip tests, through the pins only.

A Python SPI master talks to the chip exactly as the RP2 on the demo board
will, using the same host library (sw/mimic/host.py) that drives the reference
model. Because nothing here looks inside the design, the tests also run
unchanged on the gate-level netlist (make GATES=yes).
"""

import pathlib

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge, Timer

try:                                 # cocotb 2.0
    from cocotb import bridge, resume
except ImportError:                  # cocotb 2.1 and later
    from cocotb.task import bridge, resume

from mimic import regs as R
from mimic.asm import assemble_one
from mimic.drivers.jtag import JtagMaster
from mimic.host import Host, SMConfig
from mimic.peers import Tap

EXAMPLES = pathlib.Path(__file__).resolve().parents[1] / "sw" / "examples"
CLK_NS = 20                      # 50 MHz
CSN, SCK, MOSI = 0, 1, 2         # ui_in bits
MISO = 3                         # uo_out bit
UART_TX_PIN = 12                 # uo_out[4]


def example(name):
    return assemble_one((EXAMPLES / f"{name}.pio").read_text())


class SpiMaster:
    """Bit-banged SPI mode 0 master on ui_in[2:0] / uo_out[3]."""

    def __init__(self, dut, clk_per_half=4):
        self.dut = dut
        self.half = clk_per_half * CLK_NS
        self.ui = 1 << CSN       # shadow of ui_in; CSn idles high
        dut.ui_in.value = self.ui
        self.status = 0          # status byte of the last transaction

    def _set(self, bit, level):
        self.ui = (self.ui & ~(1 << bit)) | (level << bit)
        self.dut.ui_in.value = self.ui

    def set_gpio_in(self, value, mask):
        """Drive the ui_in bits that are plain GPIO inputs (3..7)."""
        self.ui = (self.ui & ~mask) | (value & mask)
        self.dut.ui_in.value = self.ui

    async def xfer(self, tx):
        rx = bytearray()
        self._set(CSN, 0)
        await Timer(self.half, unit="ns")
        for byte in tx:
            got = 0
            for bit in range(7, -1, -1):
                self._set(MOSI, (byte >> bit) & 1)
                await Timer(self.half, unit="ns")
                self._set(SCK, 1)
                got = (got << 1) | ((int(self.dut.uo_out.value) >> MISO) & 1)
                await Timer(self.half, unit="ns")
                self._set(SCK, 0)
            rx.append(got)
        await Timer(self.half, unit="ns")
        self._set(CSN, 1)
        await Timer(2 * self.half, unit="ns")
        self.status = rx[0]
        return bytes(rx)


class SpiBus:
    """The register bus as the host library sees it, carried over SPI. Its
    methods block, so the host library runs in a bridged thread."""

    def __init__(self, spi, dut):
        self.spi = spi
        self.dut = dut
        self.hostw = {}                      # state machine -> bytes per FIFO word
        self._xfer = resume(spi.xfer)
        self._wait = resume(self._cycles)

    async def _cycles(self, n):
        await ClockCycles(self.dut.clk, n)

    def _width(self, addr):
        if addr == R.IMEM_DATA:
            return 2
        if addr >= R.SM_BASE:
            sm, off = divmod(addr - R.SM_BASE, R.SM_STRIDE)
            if off in (R.SM_TXF, R.SM_RXF):
                return self.hostw.get(sm, 4)
        return 4

    def write(self, addr, data):
        n = self._width(addr)
        self._xfer(bytes([0x80 | addr]) + (data & ((1 << 8 * n) - 1)).to_bytes(n, "little"))
        if addr >= R.SM_BASE and (addr - R.SM_BASE) % R.SM_STRIDE == R.SM_EXTCTRL:
            self.hostw[(addr - R.SM_BASE) // R.SM_STRIDE] = {0: 4, 1: 1, 2: 2, 3: 4}[(data >> 8) & 3]

    def read(self, addr):
        n = self._width(addr)
        return int.from_bytes(self._xfer(bytes([addr]) + bytes(n))[1:], "little")

    def write_stream(self, addr, words):
        n = self._width(addr)
        self._xfer(bytes([0x80 | addr]) + b"".join(w.to_bytes(n, "little") for w in words))

    def read_stream(self, addr, count):
        n = self._width(addr)
        raw = self._xfer(bytes([addr]) + bytes(n * count))[1:]
        return [int.from_bytes(raw[i:i + n], "little") for i in range(0, len(raw), n)]

    def idle(self, cycles=1):
        self._wait(cycles)


async def start(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_NS, unit="ns").start())
    dut.ena.value = 1
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    spi = SpiMaster(dut)
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)
    bus = SpiBus(spi, dut)
    return spi, bus, Host(bus)


async def record(dut, bit, out):
    """Sample one uo_out bit on every clock."""
    while True:
        await RisingEdge(dut.clk)
        out.append((int(dut.uo_out.value) >> bit) & 1)


def decode_uart(wave, cycles_per_bit):
    out, i = [], 1
    while i < len(wave):
        if wave[i - 1] == 1 and wave[i] == 0:
            mid = i + cycles_per_bit // 2
            if mid + 9 * cycles_per_bit >= len(wave):
                break
            byte = sum(wave[mid + (b + 1) * cycles_per_bit] << b for b in range(8))
            assert wave[mid + 9 * cycles_per_bit] == 1, "framing error"
            out.append(byte)
            i = mid + 9 * cycles_per_bit
        else:
            i += 1
    return out


@cocotb.test()
async def identity_and_reset_values(dut):
    spi, bus, host = await start(dut)

    def body():
        assert bus.read(R.ID) == R.ID_VALUE
        info = bus.read(R.DBG_CFGINFO)
        assert info == (R.VERSION << 24) | (R.IMEM_WORDS << 16) | (4 << 8) | 4, hex(info)
        assert bus.read(R.FSTAT) == 0x0F000F00          # all FIFOs empty
        assert spi.status == 0xF0                       # TX not full x4, RX empty x4
        for sm in range(4):
            assert bus.read(R.sm_reg(sm, R.SM_EXECCTRL)) == R.EXECCTRL_RESET
            assert bus.read(R.sm_reg(sm, R.SM_SHIFTCTRL)) == R.SHIFTCTRL_RESET
            assert bus.read(R.sm_reg(sm, R.SM_PINCTRL)) == R.PINCTRL_RESET
            assert bus.read(R.sm_reg(sm, R.SM_CLKDIV)) == R.CLKDIV_RESET
    await bridge(body)()
    assert int(dut.uio_oe.value) == 0                   # nothing driven after reset


@cocotb.test()
async def program_memories(dut):
    """Each machine has its own 32 words. A stream write fills the memories
    selected in IMEM_PTR; what was written is read back through the machine
    (the memory has no read port: `jmp n`, then read the fetched instruction)."""
    spi, bus, host = await start(dut)
    a = [(i * 0x1357 + 0x2468) & 0xFFFF for i in range(32)]
    b = [(i * 0x0B0B + 0x1111) & 0xFFFF for i in range(32)]

    def body():
        assert bus.read(R.IMEM_PTR) == 0xF00                # after reset: every machine, address 0
        bus.write(R.IMEM_PTR, 0b0110 << R.IMEM_PTR_MASK_LSB)
        bus.write_stream(R.IMEM_DATA, a)                    # one transaction, 64 bytes, two memories
        assert bus.read(R.IMEM_PTR) == 0x600                # 32 words on, the address is back at 0
        bus.write(R.IMEM_PTR, (0b1000 << R.IMEM_PTR_MASK_LSB) | 30)
        bus.write_stream(R.IMEM_DATA, b[30:] + b[:30])      # starts at 30 and wraps
        assert host.read_program(1, 32) == a
        assert host.read_program(2, 32) == a
        assert host.read_program(3, 32) == b
        assert host.read_program(0, 32) == [0] * 32         # never selected: still `jmp 0`
    await bridge(body)()


@cocotb.test()
async def uart_transmit(dut):
    """Load the UART program over SPI and check the waveform on uo_out[4]."""
    spi, bus, host = await start(dut)
    wave = []
    cocotb.start_soon(record(dut, 4, wave))
    data = [0x55, 0xA3, 0x00, 0xFF, 0x4D]
    div = 2

    def body():
        prog = example("uart_tx")
        host.load_program(prog, 0)
        c = SMConfig.for_program(prog)
        c.set_out_shift(True, False, 32).set_out_pins(UART_TX_PIN, 1)
        c.set_sideset_pins(UART_TX_PIN).set_clkdiv_int_frac(div)
        c.set_host_width(8)
        host.sm_init(0, c)
        host.sm_set_pins(0, 1 << UART_TX_PIN, 1 << UART_TX_PIN)
        host.set_enabled(1)
        bus.idle(20)
        bus.write_stream(R.sm_reg(0, R.SM_TXF), data[:4])   # 4 bytes, one transaction
        bus.write(R.sm_reg(0, R.SM_TXF), data[4])
        bus.idle(len(data) * 10 * 8 * div + 200)
    await bridge(body)()
    assert decode_uart(wave, 8 * div) == data


@cocotb.test()
async def uart_loopback_two_machines(dut):
    """UART TX on machine 0 and RX on machine 1, each with its own program,
    connected by the internal loopback. Received bytes come back over
    SPI with 8 bits per FIFO word."""
    spi, bus, host = await start(dut)
    data = [0x00, 0x01, 0x7E, 0x80, 0xFF, 0x5A, 0xC3, 0x99]

    def body():
        bus.write(R.SYSCFG, 1)
        tx = example("uart_tx")
        rx = example("uart_rx")
        host.load_program(tx, 0)
        host.load_program(rx, 1)
        c = SMConfig.for_program(tx)
        c.set_out_shift(True, False, 32).set_out_pins(4, 1).set_sideset_pins(4)
        c.set_clkdiv_int_frac(2).set_host_width(8)
        host.sm_init(0, c)
        host.sm_set_pins(0, 1 << 4, 1 << 4)
        host.sm_set_pindirs(0, 1 << 4, 1 << 4)
        c = SMConfig.for_program(rx)
        c.set_in_pins(4).set_jmp_pin(4).set_in_shift(True, False, 32).set_clkdiv_int_frac(2)
        c.set_host_width(8, rx_top=True)                 # the byte is at the top of the word
        host.sm_init(1, c)
        host.enable_in_sync(0b11)
        got = []
        for chunk in (data[:4], data[4:]):
            bus.write_stream(R.sm_reg(0, R.SM_TXF), chunk)
            bus.idle(4 * 10 * 16 + 100)
            bus._xfer(bytes([R.FSTAT]))                  # one byte: just fetch the status
            assert spi.status & 0x02                     # machine 1 has data
            got += bus.read_stream(R.sm_reg(1, R.SM_RXF), 4)       # 4 bytes on the wire
        assert got == data
        assert bus.read(R.IRQ) == 0                      # no framing errors
        assert bus.read(R.FDEBUG) & 0x00FFFF0F == 0      # no overflow / underflow
    await bridge(body)()


@cocotb.test()
async def reads_have_no_side_effect_until_clocked(dut):
    """A read command that is abandoned after the address byte pops nothing."""
    spi, bus, host = await start(dut)

    def body():
        c = SMConfig()
        host.sm_init(0, c)
        for v in (0x11111111, 0x22222222):
            host.put(0, v)
            host.sm_exec(0, 0x80A0)          # pull
            host.sm_exec(0, 0xA0C7)          # mov isr, osr
            host.sm_exec(0, 0x8020)          # push
        assert host.rx_level(0) == 2
        bus._xfer(bytes([R.sm_reg(0, R.SM_RXF)]))        # address only, no data clocks
        assert host.rx_level(0) == 2
        assert host.get(0) == 0x11111111
        assert host.get(0) == 0x22222222
        assert host.rx_level(0) == 0
    await bridge(body)()


@cocotb.test()
async def narrow_fifo_words(dut):
    """A 16-bit or 8-bit word written to TX fills the 32-bit word by repetition,
    so it is at the right end for either shift direction; narrow reads take the
    low or the top bytes."""
    spi, bus, host = await start(dut)

    def body():
        for bits, word, full in ((16, 0xBEEF, 0xBEEFBEEF), (8, 0xA7, 0xA7A7A7A7)):
            for top in (False, True):
                c = SMConfig()
                c.set_host_width(bits, rx_top=top)
                c.set_in_shift(top, False, 32)   # shifting right puts new bits at the top
                host.sm_init(0, c)
                host.put(0, word)
                host.sm_exec(0, 0x80A0)          # pull
                assert bus.read(R.sm_reg(0, R.SM_DBG_OSR)) == full
                host.sm_exec(0, 0x40E0 | bits)   # in osr, <bits>: the other end of ISR stays 0
                assert bus.read(R.sm_reg(0, R.SM_DBG_ISR)) == (word << (32 - bits) if top else word)
                host.sm_exec(0, 0x8020)          # push
                assert host.get(0) == word
    await bridge(body)()


@cocotb.test()
async def jtag_through_the_pins(dut):
    """A second protocol end to end: the JTAG program is loaded over SPI and
    reads the IDCODE of a TAP model wired to uio[3:0]."""
    spi, bus, host = await start(dut)
    tap = Tap(0x4BA00477)
    tdi, tms, tdo, tck = 0, 1, 2, 3

    async def wire():
        while True:
            await RisingEdge(dut.clk)
            out = int(dut.uio_out.value) & int(dut.uio_oe.value)
            tap.step(out >> tck & 1, out >> tms & 1, out >> tdi & 1)
            dut.uio_in.value = tap.tdo << tdo
    cocotb.start_soon(wire())

    def body():
        jtag = JtagMaster(host, 0, example("jtag"), tdi, tdo, tck, clkdiv=4)
        jtag.reset()
        assert tap.state == "RTI"
        assert jtag.shift_dr(0, 32) == 0x4BA00477
        assert jtag.shift_ir(Tap.USER, 4) == 0b0101
        assert jtag.shift_dr(0xC3, 8) == 0x00
        assert tap.user == 0xC3
    await bridge(body)()
