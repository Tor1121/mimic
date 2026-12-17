# SPDX-License-Identifier: Apache-2.0
"""Whole-chip tests, through the pins only.

A Python SPI master talks to the chip exactly as the RP2 on the demo board
will, using the same host library (sw/mimic/host.py) that drives the reference
model. Because nothing here looks inside the design, the tests also run
unchanged on the gate-level netlist (make GATES=yes).
"""

import os
import pathlib

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time

try:                                 # cocotb 2.0
    from cocotb import bridge, resume
except ImportError:                  # cocotb 2.1 and later
    from cocotb.task import bridge, resume

from mimic import regs as R
from mimic.asm import assemble_one
from mimic.drivers.dmx import DmxTx
from mimic.drivers.jtag import JtagMaster
from mimic.host import Host, SMConfig
from mimic.peers import Tap, decode_dmx
from mimic.sim import Sim
from mimic.spi import SpiBus

import sys                                                                  # noqa: E402
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "sw" / "board"))
import pio_port                                                             # noqa: E402

EXAMPLES = pathlib.Path(__file__).resolve().parents[1] / "sw" / "examples"
CLK_NS = 20                      # 50 MHz
LEAD_NS = 5                      # how long before a clock edge the host's pins change (SpiMaster._lead)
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
        self.skew = 0            # ns taken from SCK's high time and given to its low time
        self.spikes = False      # the wires disturb each other (see _wait)
        self.n_spikes = 0
        self.ui = 1 << CSN       # shadow of ui_in; CSn idles high
        self.t0 = get_sim_time("ps")                 # start() makes this object as it starts the clock: a rising edge
        dut.ui_in.value = self.ui

    def _lead(self):
        """How many ns before the chip clock's rising edges this transfer's
        pin changes are to come. A transfer at the usual timing starts on a
        clock edge and has a half period of whole clocks, so every change of
        SCK, MOSI and CSn after the first would fall in the very instant in
        which the clock rises. Whether the chip's first flip-flop then takes
        the old level or the new one is not defined: it is whichever of the
        two events the simulator handles first, and that differs between
        the Verilog and a netlist of gates, and between one netlist and
        another (flow/reports/can-node-on-gates-2026-12-14.md). So such a
        transfer makes its changes LEAD_NS early, and ends LEAD_NS before a
        clock edge. The edge that takes each change is the one that took it
        in the Verilog before, and it is now the same one in every
        simulation. A transfer that follows at once starts at that distance
        from the edge and keeps it. A transfer that is not in step with the
        clock (the tests that give SCK a period or a starting point of
        their own, or spikes) is left as it is: those tests are there to
        meet every point of the clock period, the edge included."""
        in_step = (self.half % CLK_NS == 0 and self.skew % CLK_NS == 0 and not self.spikes
                   and (get_sim_time("ps") - self.t0) % (CLK_NS * 1000) == 0)
        return LEAD_NS if in_step else 0

    async def _flip(self, mask, ns):
        self.ui ^= mask
        self.dut.ui_in.value = self.ui
        await Timer(ns, unit="ns")
        self.ui ^= mask
        self.dut.ui_in.value = self.ui

    async def _wait(self, ns, moved, data=1 << MOSI):
        """Wait `ns` after the wire `moved` (SCK or CSN) has changed. With
        `spikes`, the wires disturb each other meanwhile, the way wires that
        run side by side on a board do: 2 ns after the change every other
        wire of the port (the other of SCK and CSn, and the data wires
        `data`) shows the wrong level for 12 ns, and 42 ns after it the wire
        that changed does. 12 ns is less than one period of the chip's
        clock, so a spike is in one sample at the most. For the second one
        `ns` must be 80 or more: it then misses the sample after the wire's
        own change and the last one before its next."""
        if not self.spikes:
            await Timer(ns, unit="ns")
            return
        assert ns >= 4 * CLK_NS
        other = (1 << SCK) if moved == CSN else (1 << CSN)
        await Timer(2, unit="ns")
        await self._flip(other | data, 12)
        await Timer(28, unit="ns")
        await self._flip(1 << moved, 12)
        await Timer(ns - 54, unit="ns")
        self.n_spikes += 2

    def _set(self, bit, level):
        self.ui = (self.ui & ~(1 << bit)) | (level << bit)
        self.dut.ui_in.value = self.ui

    def set_gpio_in(self, value, mask):
        """Drive the ui_in bits that are plain GPIO inputs (3..7)."""
        self.ui = (self.ui & ~mask) | (value & mask)
        self.dut.ui_in.value = self.ui

    async def xfer(self, tx):
        rx = bytearray()
        low, high = self.half + self.skew, self.half - self.skew
        lead = self._lead()
        self._set(CSN, 0)
        await self._wait(self.half - lead, CSN)
        for byte in tx:
            got = 0
            for bit in range(7, -1, -1):
                self._set(MOSI, (byte >> bit) & 1)
                await self._wait(low, SCK)
                self._set(SCK, 1)
                got = (got << 1) | ((int(self.dut.uo_out.value) >> MISO) & 1)
                await self._wait(high, SCK)
                self._set(SCK, 0)
            rx.append(got)
        await self._wait(self.half, SCK)
        self._set(CSN, 1)
        await self._wait(2 * self.half, CSN)
        return bytes(rx)


    async def xfer_nibble(self, tx):
        """The same exchange with the data on four lines (SYSCFG.HOSTNIB_W,
        HOSTNIB_R): the command byte as always, then every byte as two half
        bytes, the high one first. Written on ui_in[5:2], read from
        uo_out[3:0]. Afterwards ui_in[5:3] are what they were."""
        rx = bytearray()
        before = self.ui
        write = bool(tx[0] & 0x80)
        low, high = self.half + self.skew, self.half - self.skew
        four = 15 << MOSI
        lead = self._lead()
        self._set(CSN, 0)
        await self._wait(self.half - lead, CSN)
        got = 0
        for bit in range(7, -1, -1):
            self._set(MOSI, (tx[0] >> bit) & 1)
            await self._wait(low, SCK)
            self._set(SCK, 1)
            got = (got << 1) | ((int(self.dut.uo_out.value) >> MISO) & 1)
            await self._wait(high, SCK)
            self._set(SCK, 0)
        rx.append(got)
        for byte in tx[1:]:
            got = 0
            for half_byte in (byte >> 4, byte & 15):
                if write:
                    self.ui = (self.ui & ~four) | (half_byte << MOSI)
                    self.dut.ui_in.value = self.ui
                await self._wait(low, SCK, four if write else 1 << MOSI)
                self._set(SCK, 1)
                got = (got << 4) | (int(self.dut.uo_out.value) & 15)
                await self._wait(high, SCK, four if write else 1 << MOSI)
                self._set(SCK, 0)
            rx.append(0 if write else got)
        await self._wait(self.half, SCK)
        self._set(CSN, 1)
        self.ui = (self.ui & ~(7 << (MOSI + 1))) | (before & (7 << (MOSI + 1)))
        self.dut.ui_in.value = self.ui
        await self._wait(2 * self.half, CSN)
        return bytes(rx)


async def cycles(dut, n):
    await ClockCycles(dut.clk, n)


async def start(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_NS, unit="ns").start())
    dut.ena.value = 1
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    spi = SpiMaster(dut)
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)
    # The bus class is the library's, the one the board uses on the real chip;
    # its methods block, so the host library runs in a bridged thread.
    wait = resume(cycles)
    bus = SpiBus(resume(spi.xfer), lambda n: wait(dut, n), xfer_nibble=resume(spi.xfer_nibble))
    return spi, bus, Host(bus)


async def record(dut, bit, out):
    """Sample one uo_out bit on every clock. Only that bit: another pad may
    hold an unknown value in simulation without it being this one's affair
    (the SPI data-out pad does while the address bits of an access pass by
    the address of a store word that was never written)."""
    while True:
        await RisingEdge(dut.clk)
        out.append(int(dut.uo_out.value[bit]))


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
        assert bus.status == 0xF0                       # TX not full x4, RX empty x4
        for sm in range(4):
            assert bus.read(R.sm_reg(sm, R.SM_EXECCTRL)) == R.EXECCTRL_RESET
            assert bus.read(R.sm_reg(sm, R.SM_SHIFTCTRL)) == R.SHIFTCTRL_RESET
            assert bus.read(R.sm_reg(sm, R.SM_PINCTRL)) == R.PINCTRL_RESET
            assert bus.read(R.sm_reg(sm, R.SM_CLKDIV)) == R.CLKDIV_RESET
    await bridge(body)()
    assert int(dut.uio_oe.value) == 0                   # nothing driven after reset


@cocotb.test()
async def reset_held_releases_the_pads(dut):
    """A machine drives pads; then rst_n goes low and stays low. From the
    first moment, and for as long as it is held, no bidirectional pad is
    driven and every output is low, clock or no clock edge."""
    spi, bus, host = await start(dut)

    def body():
        prog = example("uart_tx")
        host.load_program(prog, 0)
        c = SMConfig.for_program(prog)
        c.set_out_pins(0, 8).set_set_pins(0, 5).set_sideset_pins(UART_TX_PIN)
        host.sm_init(0, c)
        host.sm_set_pins(0, 0xFF | 1 << UART_TX_PIN, 0xFF | 1 << UART_TX_PIN)
        host.sm_set_pindirs(0, 0xFF, 0xFF)          # the eight bidirectional pads driven high
        bus.idle(10)
    await bridge(body)()
    assert int(dut.uio_oe.value) == 0xFF and int(dut.uio_out.value) == 0xFF
    assert int(dut.uo_out.value) & (1 << UART_TX_PIN - 8)
    await Timer(3, unit="ns")
    dut.rst_n.value = 0                             # between two clock edges
    await Timer(1, unit="ns")
    assert int(dut.uio_oe.value) == 0 and int(dut.uo_out.value) == 0
    for _ in range(6):
        await ClockCycles(dut.clk, 1)
        await Timer(1, unit="ns")
        assert int(dut.uio_oe.value) == 0 and int(dut.uo_out.value) == 0
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)


@cocotb.test()
async def host_interrupt_pin(dut):
    """uo_out[2] is the machines' pin 10 until SYSCFG.IRQ_PIN_EN hands it to
    the host interrupt. Then it is high exactly while a cause enabled in
    INTE is there, here "machine 1's RX FIFO holds a word", whatever pin 10
    does; with the bit off again it is pin 10 once more."""
    spi, bus, host = await start(dut)
    wave, marks = [], []
    cocotb.start_soon(record(dut, 2, wave))

    def expect(level, what):
        bus.idle(20)
        marks.append((len(wave), level, what))
        bus.idle(20)

    def body():
        c = SMConfig()
        c.set_set_pins(10, 1)
        host.sm_init(1, c)
        host.sm_set_pins(1, 1 << 10, 1 << 10)
        expect(1, "pin 10 high")
        bus.write(R.INTE, 1 << 1)                            # machine 1's RX FIFO is not empty
        expect(1, "a cause enabled, the pin not handed over: still pin 10")
        bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB)
        expect(0, "the interrupt pin, no cause: low although pin 10 is high")
        host.sm_exec(1, 0x8020)                              # push: a word in the RX FIFO
        expect(1, "the cause is there")
        host.sm_set_pins(1, 0, 1 << 10)
        expect(1, "pin 10 low makes no difference")
        assert bus.read(R.INTR) & 0xF == 1 << 1
        bus.write(R.INTE, 1 << 0)                            # another machine's FIFO: not ours
        expect(0, "the cause is not enabled")
        bus.write(R.INTE, 1 << 1)
        expect(1, "enabled again")
        host.get(1)
        expect(0, "the word has been read: the cause is gone")
        host.sm_exec(1, 0x8020)
        expect(1, "a second word")
        bus.write(R.SYSCFG, 0)
        expect(0, "pin 10 again, which is low")
        host.sm_set_pins(1, 1 << 10, 1 << 10)
        expect(1, "pin 10 again, now high")
    await bridge(body)()
    for at, level, what in marks:
        assert wave[at] == level, what


@cocotb.test()
async def settings_out_of_range(dut):
    """Two settings a careful host never writes, with the answer
    docs/isa.md and docs/registers.md give for them. An OUT count above 32
    is 32, here from pin 31 on, so the pads get bits 1 to 16 of the word.
    And `PAIR` = 15 names a pair whose second pad does not exist: it reads
    low, so pin 27 ("the pair is driven") is pad 15's level alone."""
    spi, bus, host = await start(dut)

    def body():
        c = SMConfig()
        host.sm_init(0, c)
        pinctrl = R.sm_reg(0, R.SM_PINCTRL)
        bus.write(pinctrl, (bus.read(pinctrl) & ~((0x3F << R.PINCTRL_OUT_COUNT_LSB) | 0x1F))
                  | (33 << R.PINCTRL_OUT_COUNT_LSB) | 31)
        host.put(0, 0x5A5AC33C)
        host.sm_exec(0, 0x80A0)                              # pull
        host.sm_exec(0, 0x6000)                              # out pins, 32
        assert bus.read(R.DBG_PADOUT) == (0x5A5AC33C >> 1) & 0xFFFF

        bus.write(R.CODER_CTRL, (1 << R.CODER_PAIR_EN_LSB) | (15 << R.CODER_PAIR_LSB))
        c = SMConfig()
        c.set_in_pins(27).set_coder()                        # pin 27 is there for machines that use the coder
        host.sm_init(0, c)
        for level in (0, 1, 0):
            spi.set_gpio_in(level << 7, 1 << 7)              # pad 15's input
            bus.idle(6)
            host.sm_exec(0, 0xA0C0)                          # mov isr, pins
            assert bus.read(R.sm_reg(0, R.SM_DBG_ISR)) & 1 == level, level
    await bridge(body)()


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
            assert bus.poll() & 0x02                     # one byte on the wire: machine 1 has data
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
        bus.xfer(bytes([R.sm_reg(0, R.SM_RXF)]))         # address only, no data clocks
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


@cocotb.test()
async def a_program_answers_to_an_address(dut):
    """PIN_MATCH and pin 26 through the pins: a machine drives uio[0] high
    while uio[7:4] read 1011 and uio[3] is low, and for no other address,
    with or without the strobe."""
    spi, bus, host = await start(dut)
    prog = example("address_match")

    def setup():
        host.load_program(prog, 0)
        c = SMConfig.for_program(prog)
        c.set_in_pins(R.VPIN_MATCH).set_set_pins(0, 1)
        host.sm_init(0, c)
        host.sm_set_pindirs(0, 1, 1)
        host.pin_match({7: 1, 6: 0, 5: 1, 4: 1, 3: 0})
        assert bus.read(R.PIN_MATCH) == (0b11111000 << 16) | 0b10110000
        host.set_enabled(1)
    await bridge(setup)()

    async def answer(address, strobe_low):
        dut.uio_in.value = (address << 4) | (0 if strobe_low else 1 << 3)
        await ClockCycles(dut.clk, 12)
        assert int(dut.uio_oe.value) & 1 == 1
        return int(dut.uio_out.value) & 1

    assert await answer(0b1011, False) == 0
    assert await answer(0b1011, True) == 1
    assert await answer(0b1011, False) == 0
    for other in range(16):
        assert await answer(other, True) == (1 if other == 0b1011 else 0), other
        await answer(other, False)
    # how soon: the answer is on the pad five clocks after the pads match
    dut.uio_in.value = 0b1011 << 4
    seen = []
    for _ in range(8):
        await ClockCycles(dut.clk, 1)
        seen.append(int(dut.uio_out.value) & 1)
    assert seen.index(1) in (4, 5), seen      # (the pads are set between two clock edges here)


@cocotb.test()
async def spi_clock_at_any_phase(dut):
    """The host's SPI clock is not related to the chip's clock. Run
    transactions at SCK periods from the documented limit (clk/8) down to
    slow, none a multiple of the clock period but the first, and start each at
    a different point in the clock period."""
    spi, bus, host = await start(dut)
    halves = [int(h) for h in os.environ.get("SPI_HALF_NS", "80,83,97,211").split(",")]
    bad = []
    for half in halves:
        spi.half = half
        for phase in (1, 3, 7, 11, 13, 17, 19):
            await Timer(phase, unit="ns")
            value = (0x9E3779B1 * (half + phase)) & 0xFFFFFF00           # CLKDIV keeps bits 31..8

            def body():
                ok = bus.read(R.ID) == R.ID_VALUE
                bus.write(R.sm_reg(2, R.SM_CLKDIV), value)
                ok &= bus.read(R.sm_reg(2, R.SM_CLKDIV)) == value
                if phase == 7:                                           # and a stream: 8 bytes, 2 words
                    bus.write_stream(R.sm_reg(1, R.SM_TXF), [value ^ 0x5A5A5A5A, value])
                    ok &= bus.read(R.FLEVEL) == 2 << 8
                    host.sm_clear_fifos(1)
                return ok
            if not await bridge(body)():
                bad.append((half, phase))
    assert not bad, f"failed at (SCK half period in ns, phase in ns): {bad}"


@cocotb.test()
async def driven_by_a_pico_s_pio(dut):
    """The host is a Raspberry Pi Pico whose PIO runs the program of
    sw/board/pio_port.py, and the chip's reference model plays that PIO: the
    two speak the same instructions. Its pads are wired to the chip's pins
    here as the Pico's would be on a board: one pad is SCK, four are the
    lines the host writes on, four inputs are the lines it reads. The host
    library talks through `pio_port.PioPort`, as it will on the Pico.

    Through that port and nothing else: registers on one line; a program
    loaded; four words into a FIFO and back out on four lines; the same on
    one line again; a transaction of the status byte alone. Then the four
    words once more with a host that takes 37 of the machine's clocks over
    every word it puts and every byte it gets, as MicroPython does: the
    Pico's machine then waits on its FIFOs in the middle of a transaction,
    with SCK held where it was.

    The machine's clock is 23 ns, so SCK's half period is 92 ns, 4.6 of the
    chip's clocks and no multiple of them. The model's two flip-flops on its
    inputs are bypassed for the four lines it reads: on a Pico they take two
    clocks of 8 ns, not two of the machine's divided clocks."""
    spi, bus, host = await start(dut)
    PICO_NS = 23
    SCK_PAD, OUT_PAD, IN_PAD = 8, 9, 0
    pico = Sim()
    prog = assemble_one(pio_port.SOURCE)
    assert tuple(prog.instructions) == pio_port.WORDS
    cfg = SMConfig.for_program(prog)
    cfg.set_sideset_pins(SCK_PAD)
    cfg.set_out_pins(OUT_PAD, 4)
    cfg.set_in_pins(IN_PAD)
    cfg.set_out_shift(False, True, 32)
    cfg.set_in_shift(False, True, 8)
    pico.bus.write(R.INPUT_SYNC_BYPASS, 15 << IN_PAD)
    pico.host.load_program(prog, 0)
    pico.host.sm_init(0, cfg)
    pico.host.set_enabled(1 << 0)

    async def tick():
        await Timer(PICO_NS, unit="ns")
        return int(dut.uo_out.value) & 15                               # the four lines the Pico reads

    async def drive(pads):
        spi.ui = (spi.ui & ~0x3E) | ((pads >> SCK_PAD & 1) << SCK) | ((pads >> OUT_PAD & 15) << MOSI)
        dut.ui_in.value = spi.ui

    async def chip_select(level):
        spi._set(CSN, level)

    def clock(op=None):                                                 # one clock of the Pico's machine
        seen = resume(tick)()
        got = pico.model.step(seen << IN_PAD, op)
        resume(drive)(pico.model.pads_out)
        return got

    lag = [0]                                                           # clocks the host takes before each access

    def put(word):
        for _ in range(lag[0]):
            clock()
        while clock(("r", R.FLEVEL)) & 15 >= 4:
            pass
        clock(("w", R.sm_reg(0, R.SM_TXF), word))

    def get():
        for _ in range(lag[0]):
            clock()
        while not clock(("r", R.FLEVEL)) >> 4 & 15:
            pass
        return clock(("r", R.sm_reg(0, R.SM_RXF))) & 0xFF

    def select(level):
        clock()
        clock()
        resume(chip_select)(level)
        clock()
        clock()

    port = pio_port.PioPort(put, get, select)
    wait = resume(cycles)
    pbus = SpiBus(port.xfer, lambda n: wait(dut, n), xfer_nibble=port.xfer_nibble)
    phost = Host(pbus)
    echo = assemble_one("""
        .program echo
        again:
            pull block
            mov isr, osr
            push block
            jmp again
    """)
    words = [0x12345678, 0x9ABCDEF0, 0x0F1E2D3C, 0x80000001]

    def through_the_pico():
        said = []
        said.append(pbus.read(R.ID) == R.ID_VALUE)                      # a register, on one line
        pbus.write(R.sm_reg(2, R.SM_CLKDIV), 0x00050000)
        said.append(pbus.read(R.sm_reg(2, R.SM_CLKDIV)) == 0x00050000)
        phost.load_program(echo, 1)                                     # the program memory
        said.append(phost.read_program(1, len(echo.instructions)) == echo.instructions)
        phost.sm_init(1, SMConfig())
        pbus.write(R.SYSCFG, pio_port.FOUR_LINES)
        said.append(pbus.read(R.SYSCFG) == pio_port.FOUR_LINES)
        pbus.write_stream(R.sm_reg(1, R.SM_TXF), words)                 # four words, four bits to a clock
        said.append(phost.tx_level(1) == 4)
        phost.set_enabled(1 << 1)
        pbus.idle(40)
        said.append(pbus.read_stream(R.sm_reg(1, R.SM_RXF), 3) == words[:3])
        said.append(pbus.status == 0xF2)                                # RX 1 not empty, seen with the command byte
        said.append(phost.get(1) == words[3])
        said.append(pbus.poll() == 0xF0)                                # the status byte alone
        pbus.write(R.SYSCFG, 0)
        phost.put(1, 0xCAFE0042)                                        # and on one line again
        pbus.idle(40)
        said.append(phost.get(1) == 0xCAFE0042)
        lag[0] = 37                                                     # a slow host: the Pico's machine waits
        pbus.write(R.SYSCFG, pio_port.FOUR_LINES)
        pbus.write_stream(R.sm_reg(1, R.SM_TXF), words[::-1])
        pbus.idle(40)
        said.append(pbus.read_stream(R.sm_reg(1, R.SM_RXF), 4) == words[::-1])
        said.append(pbus.read(R.ID) == R.ID_VALUE)
        return said
    said = await bridge(through_the_pico)()
    assert all(said), f"through the Pico's PIO, in order: {said}"


async def writes_at_speed(dut, syscfg, timings):
    """Written with SCK as `timings` say, (half period, high time shortened
    by) in ns, each from three points in the clock period: a configuration
    register, four words into a FIFO in one transaction, and a program. All
    of it is read back at the ordinary speed: the register, the four words
    after a machine has moved them to its RX FIFO, the program word by
    word."""
    spi, bus, host = await start(dut)
    echo = assemble_one("""
        .program echo
        again:
            pull block
            mov isr, osr
            push block
            jmp again
    """)
    bad = []
    if os.environ.get("SPI_WRITE_NS"):                                   # by hand: "half:skew,half:skew"
        timings = [tuple(int(v) for v in t.split(":")) for t in os.environ["SPI_WRITE_NS"].split(",")]

    def prepare():
        bus.write(R.SYSCFG, syscfg)
        host.set_enabled(1 << 1, False)
        host.load_program(echo, 1)
        host.sm_clear_fifos(1)
        host.sm_exec(1, 0x0000)                                          # jmp 0
    for half, skew in timings:
        for phase in (1, 7, 13):
            await bridge(prepare)()
            await Timer(phase, unit="ns")
            seed = 0x9E3779B1 * (half + phase + 3 * skew)
            value = seed & 0xFFFFFF00                                    # CLKDIV keeps bits 31..8
            words = [(seed ^ 0x5A5A5A5A) & 0xFFFFFFFF, value, ~seed & 0xFFFFFFFF, 0x80000001]
            program = [(seed >> k) & 0xFFFF for k in (0, 3, 7, 11, 16)]

            def fast():
                bus.write(R.sm_reg(2, R.SM_CLKDIV), value)
                bus.write_stream(R.sm_reg(1, R.SM_TXF), words)
                host.load_program(program, 3)
            spi.half, spi.skew = half, skew
            await bridge(fast)()
            spi.half, spi.skew = 4 * CLK_NS, 0

            def check():
                ok = bus.read(R.sm_reg(2, R.SM_CLKDIV)) == value
                ok &= host.tx_level(1) == 4
                host.set_enabled(1 << 1)
                bus.idle(40)
                ok &= bus.read_stream(R.sm_reg(1, R.SM_RXF), 4) == words
                ok &= host.read_program(3, len(program)) == program
                return ok
            if not await bridge(check)():
                bad.append((half, skew, phase))
    assert not bad, f"failed at (SCK half period, high time shortened by, phase; all in ns): {bad}"


@cocotb.test()
async def spi_writes_at_a_sixth_of_the_clock(dut):
    """A transaction that only writes may run with SCK at a sixth of the
    chip's clock, where one that reads needs an eighth (docs/registers.md,
    "SPI framing"). The spike filter is on, as it is from reset, and it
    wants two samples of each level of SCK. So here each level lasts three
    clocks or a little more, and then SCK is made uneven: 45 ns high and
    75 low, and the other way round, with the clock 20 ns."""
    await writes_at_speed(dut, 0, [(60, 0), (63, 0), (71, 0), (60, 15), (60, -15)])


@cocotb.test()
async def spi_writes_at_a_quarter_of_the_clock(dut):
    """With the spike filter switched off (SYSCFG.HOSTFILT_OFF) one sample
    of each level of SCK is enough for a write, and a transaction that only
    writes may run at a quarter of the chip's clock. Each level lasts two
    clocks or a little more, and then SCK is made uneven: 25 ns high and
    55 low, and the other way round, with the clock 20 ns."""
    await writes_at_speed(dut, 1 << R.SYSCFG_HOSTFILT_OFF_LSB, [(40, 0), (43, 0), (53, 0), (40, 15), (40, -15)])


@cocotb.test()
async def spikes_on_the_host_port(dut):
    """On a board the wires of the host port run side by side, and a change
    on one puts a short spike on its neighbours. (On the bench of December
    11 that made 20 of 50 program reads wrong until the clock and chip
    select wires were moved apart.) Here every change of SCK puts a spike of
    12 ns on chip select and on the data wires, every change of chip select
    puts one on SCK and the data wires, and SCK and chip select each get a
    second one in the middle of their own level. With the filter on, as it
    is from reset, every transaction is right: registers, a FIFO written and
    read on one line and on four, a program. With the filter switched off
    and the very same spikes, they are not."""
    spi, bus, host = await start(dut)
    echo = assemble_one("""
        .program echo
        again:
            pull block
            mov isr, osr
            push block
            jmp again
    """)
    W, RD = 1 << R.SYSCFG_HOSTNIB_W_LSB, 1 << R.SYSCFG_HOSTNIB_R_LSB
    OFF = 1 << R.SYSCFG_HOSTFILT_OFF_LSB

    def prepare(syscfg):
        bus.write(R.SYSCFG, 0)
        host.set_enabled(1 << 1, False)
        host.load_program(echo, 1)
        host.sm_clear_fifos(1)
        host.sm_exec(1, 0x0000)                                          # jmp 0
        host.set_enabled(1 << 1)
        bus.write(R.SYSCFG, syscfg)

    def work(seed):
        value = seed & 0xFFFFFF00                                        # CLKDIV keeps bits 31..8
        words = [(seed ^ 0x5A5A5A5A) & 0xFFFFFFFF, value, ~seed & 0xFFFFFFFF, 0x80000001]
        program = [(seed >> k) & 0xFFFF for k in (0, 3, 7, 11, 16)]
        right = 0
        right += bus.read(R.ID) == R.ID_VALUE
        bus.write(R.sm_reg(2, R.SM_CLKDIV), value)
        right += bus.read(R.sm_reg(2, R.SM_CLKDIV)) == value
        bus.write_stream(R.sm_reg(1, R.SM_TXF), words)
        bus.idle(40)
        right += bus.read_stream(R.sm_reg(1, R.SM_RXF), 4) == words
        host.load_program(program, 3)
        right += host.read_program(3, len(program)) == program
        return right

    bad, runs = [], 0
    for syscfg in (0, W | RD):
        for half, phase in ((80, 1), (80, 7), (80, 13), (80, 19), (83, 3), (83, 11), (97, 5), (97, 17), (211, 9)):
            await bridge(prepare)(syscfg)
            await Timer(phase, unit="ns")
            spi.half, spi.spikes = half, True
            right = await bridge(work)(0x9E3779B1 * (half + phase + syscfg))
            spi.half, spi.spikes = 4 * CLK_NS, False
            runs += 1
            if right != 4:
                bad.append((syscfg, half, phase, right))
    assert not bad, f"failed at (SYSCFG, SCK half period in ns, phase in ns, parts right of 4): {bad}"
    assert spi.n_spikes > 20000, f"only {spi.n_spikes} spikes in {runs} runs"
    dut._log.info(f"{spi.n_spikes} spikes in {runs} runs, every transaction right")

    # the same without the filter: the spikes do what they did on the bench
    # (with SCK no multiple of the clock, so that the spikes meet a sample)
    wrong = 0
    for half, phase in ((83, 1), (83, 7), (97, 13), (97, 19)):
        await bridge(prepare)(OFF)
        await Timer(phase, unit="ns")
        spi.half, spi.spikes = half, True
        wrong += await bridge(work)(0x9E3779B1 * phase) != 4
        spi.half, spi.spikes = 4 * CLK_NS, False
        await Timer(400, unit="ns")
    assert wrong == 4, f"without the filter, {4 - wrong} of 4 runs were right all the same"

    # those writes went wherever the spikes sent them: start the chip again
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)
    await bridge(prepare)(0)
    assert await bridge(work)(0x12345678) == 4


@cocotb.test()
async def fifo_data_on_four_lines(dut):
    """SYSCFG.HOSTNIB_W and HOSTNIB_R: the data of a FIFO register's
    transaction travels four bits to an SPI clock, written on ui_in[5:2] and
    read from uo_out[3:0]. Each direction alone and both together, words of
    32, 16 and 8 bits, with writes at the ordinary speed, at a sixth of the
    clock, and at a quarter with the spike filter switched off. Every other
    register stays on one line while the mode is on,
    and pins 8 to 10 are the machines' at every clock outside such a read:
    during writes on four lines, during every other transaction, between
    transactions."""
    spi, bus, host = await start(dut)
    echo = assemble_one("""
        .program echo
        again:
            pull block
            mov isr, osr
            push block
            jmp again
    """)
    high = assemble_one(".program high\n set pins, 5\nstay:\n jmp stay\n")
    W, RD = 1 << R.SYSCFG_HOSTNIB_W_LSB, 1 << R.SYSCFG_HOSTNIB_R_LSB
    bad = []

    def prepare():
        host.load_program(high, 0)                                       # pins 8 and 10 high, 9 low
        host.sm_init(0, SMConfig().set_set_pins(8, 3))
        host.set_enabled(1 << 0)
    await bridge(prepare)()
    assert int(dut.uo_out.value) & 7 == 5

    reading = [False]                                                    # a read on four lines is under way
    seen = set()                                                         # uo_out[2:0] at every other clock

    async def watch():
        while True:
            await RisingEdge(dut.clk)
            if not reading[0]:
                seen.add(int(dut.uo_out.value) & 7)
    watcher = cocotb.start_soon(watch())

    for mode in (W, RD, W | RD):
        for bits in (32, 16, 8):
            for half in (80, 60, 40) if mode & W else (80,):             # ns: clk/8, and clk/6 and clk/4 for the writes
                # clk/4 is for a port without the spike filter
                syscfg = mode | (1 << R.SYSCFG_HOSTFILT_OFF_LSB if half == 40 else 0)
                mask = (1 << bits) - 1
                seed = 0x9E3779B1 * (mode + bits + half)
                words = [w & mask for w in (seed, seed >> 5, ~seed, 0x80000001 ^ (seed >> 9))]
                div = seed & 0x00FFFF00 | 0x00010000

                def setup():
                    host.set_enabled(1 << 1, False)
                    bus.write(R.SYSCFG, 0)
                    host.load_program(echo, 1)
                    host.sm_init(1, SMConfig().set_host_width(bits))
                    bus.write(R.SYSCFG, syscfg)
                await bridge(setup)()

                def fast():
                    bus.write_stream(R.sm_reg(1, R.SM_TXF), words)
                spi.half = half
                await bridge(fast)()
                spi.half = 4 * CLK_NS

                def check():
                    ok = bus.read(R.SYSCFG) == syscfg                    # other registers: one line, as always
                    ok &= bus.read(R.ID) == R.ID_VALUE
                    bus.write(R.sm_reg(2, R.SM_CLKDIV), div)
                    ok &= bus.read(R.sm_reg(2, R.SM_CLKDIV)) == div
                    ok &= host.tx_level(1) == 4
                    host.set_enabled(1 << 1)
                    bus.idle(40)
                    reading[0] = bool(mode & RD)
                    ok &= bus.read_stream(R.sm_reg(1, R.SM_RXF), 3) == words[:3]
                    ok &= bus.status == 0xF2                             # taken with the command byte: RX 1 not empty
                    ok &= host.get(1) == words[3]                        # a single word, the same way
                    reading[0] = False
                    ok &= host.rx_level(1) == 0
                    return ok
                if not await bridge(check)():
                    bad.append((mode, bits, half))
    watcher.cancel()
    assert not bad, f"failed at (SYSCFG, bits to a word, SCK half period in ns): {bad}"
    assert seen == {5}, f"pins 8 to 10 were not the machines' outside a read on four lines: {seen}"

    def leave():
        bus.write(R.SYSCFG, 0)
        host.put(1, 0xA5)                                                # on one line again (words of 8 bits still)
        bus.idle(40)
        return host.get(1)
    assert await bridge(leave)() == 0xA5


@cocotb.test()
async def dmx512_frame(dut):
    """The program written in docs/tutorial.md, with its driver as it is: a
    DMX512 frame (break, mark, start code, slots of 8N2 at four machine cycles
    a bit) on uo_out[5]. The divider is 10, so the SPI host is slower than the
    slots: the line idles between them, which the protocol allows."""
    spi, bus, host = await start(dut)
    wave = []
    cocotb.start_soon(record(dut, 5, wave))
    slots = [0xA5, 0x3C, 0xFF, 0x00, 0x81]
    begin = []

    def body():
        dmx = DmxTx(host, 3, example("dmx_tx"), 13, clk_hz=10 * 1e6)
        begin.append(len(wave))
        dmx.send(slots)
        while not dmx.idle():
            bus.idle(100)
        dmx.send(slots[::-1], start_code=0xCC)
        while not dmx.idle():
            bus.idle(100)
        bus.idle(200)
    await bridge(body)()
    assert decode_dmx(wave[begin[0]::10]) == [[0] + slots, [0xCC] + slots[::-1]]


@cocotb.test()
async def dmx_to_led_strip(dut):
    """A lighting desk and an LED strip on one chip. Machine 3 is the desk:
    it sends DMX512 frames on uo_out[4] (dmx_tx, fed by the host). Machines
    0 and 1, joined by a FIFO link, hear them through the internal loopback
    and pass every level on to an LED strip on uo_out[5] (dmx_rx, leds).
    Between the desk and the strip the host does nothing. (The host here is
    slower than a desk and leaves pauses between slots, so the strip's
    reset is taken as 280 us, as for the newer strips, not 50.)"""
    from mimic.asm import assemble
    from mimic.drivers.dmx import DmxToLeds
    from mimic.peers import decode_leds
    spi, bus, host = await start(dut)
    wave = []
    cocotb.start_soon(record(dut, 5, wave))
    first, second = [10, 20, 30, 255, 0, 128], [1, 2, 3]

    def body():
        bus.write(R.SYSCFG, 1 << R.SYSCFG_LOOPBACK_LSB)
        desk = DmxTx(host, 3, example("dmx_tx"), 12, clk_hz=8e6)            # 32 clocks a DMX bit
        DmxToLeds(host, 0, assemble((EXAMPLES / "dmx_rx.pio").read_text()), 12, 13, clk_hz=8e6)    # 10 clocks an LED bit
        for levels in (first, second):
            desk.send(levels)
            while not desk.idle():
                bus.idle(100)
            bus.idle(3000)
    await bridge(body)()
    assert decode_leds(wave, 10, 2240) == [first, second]


@cocotb.test()
async def fifo_link_relay(dut):
    """Three machines in a row: a UART transmitter fed by the host, a UART
    receiver listening to it through the internal loopback, and a second
    transmitter at another baud rate whose TX FIFO is linked to the
    receiver's RX FIFO. After the first transmitter's bytes are written the
    host does nothing: the relayed bytes are decoded from uo_out[5]."""
    spi, bus, host = await start(dut)
    wave = []
    cocotb.start_soon(record(dut, 5, wave))
    data = [0x4D, 0x00, 0xFF, 0xA5, 0x3C, 0x81]
    begin = []

    def body():
        from mimic.asm import assemble
        relay = assemble((EXAMPLES / "bridge.pio").read_text())["uart_tx_top"]
        bus.write(R.SYSCFG, 1)
        tx, rx = example("uart_tx"), example("uart_rx")
        host.load_program(tx, 0)
        host.load_program(rx, 1)
        host.load_program(relay, 2)
        c = SMConfig.for_program(tx)
        c.set_out_shift(True, False, 32).set_out_pins(4, 1).set_sideset_pins(4)
        c.set_clkdiv_int_frac(3).set_host_width(8)
        host.sm_init(0, c)
        host.sm_set_pins(0, 1 << 4, 1 << 4)
        host.sm_set_pindirs(0, 1 << 4, 1 << 4)
        c = SMConfig.for_program(rx)
        c.set_in_pins(4).set_jmp_pin(4).set_in_shift(True, False, 32).set_clkdiv_int_frac(3)
        host.sm_init(1, c)
        c = SMConfig.for_program(relay)
        c.set_out_shift(True, False, 32).set_out_pins(13, 1).set_sideset_pins(13)
        c.set_clkdiv_int_frac(2).set_tx_link()
        host.sm_init(2, c)
        host.sm_set_pins(2, 1 << 13, 1 << 13)
        host.enable_in_sync(0b111)
        begin.append(len(wave))
        bus.write_stream(R.sm_reg(0, R.SM_TXF), data[:4])
        bus.idle(4 * 10 * 24)
        bus.write_stream(R.sm_reg(0, R.SM_TXF), data[4:])
        bus.idle(4 * 10 * 24 + 300)
        assert bus.read(R.FLEVEL) == 0                   # everything has passed through
        assert bus.read(R.IRQ) == 0
        assert bus.read(R.FDEBUG) & 0x00FFFF0F == 0
    await bridge(body)()
    assert decode_uart(wave[begin[0]:], 8 * 2) == data


@cocotb.test()
async def crc_unit_sends_and_checks(dut):
    """A packet with a CRC that is never in a FIFO: crc_send on machine 3
    appends the USB CRC16 to the bits it was given (decoded from uo_out[5]
    and compared with the textbook register), then crc_check on machine 2
    receives a good and a damaged packet through the internal loopback and
    says which is which on two IRQ flags."""
    spi, bus, host = await start(dut)
    wave = []
    cocotb.start_soon(record(dut, 5, wave))
    LINE, BIT = 13, 16                                   # pin; clocks per bit
    data = [0x80, 0x06, 0x00, 0x01, 0x00, 0x00, 0x12, 0x00]         # a USB GET_DESCRIPTOR request
    bits = [(c >> i) & 1 for c in data for i in range(8)]
    reg = 0xFFFF                                         # CRC-16, bits in wire order
    for b in bits:
        reg = ((reg << 1) & 0xFFFF) ^ (0x8005 if (reg >> 15) ^ b else 0)
    packet = bits + [((reg ^ 0xFFFF) >> i) & 1 for i in range(15, -1, -1)]
    marks, seen = [], []

    def body():
        from mimic.asm import assemble
        progs = assemble((EXAMPLES / "crc.pio").read_text())
        bus.write(R.SYSCFG, 1)
        host.crc_config(1, 16, 0x8005, residue=0x800D, init_ones=True, send_inverted=True)
        host.load_program(progs["crc_send"], 3)
        host.load_program(progs["crc_check"], 2)

        def setup(sender_attached):
            host.set_enabled(0b1100, False)
            c = SMConfig.for_program(progs["crc_send"])
            c.set_set_pins(R.VPIN_CRC_LSB, 3).set_out_pins(LINE, 1).set_sideset_pins(LINE)
            c.set_out_shift(True, True, 32).set_fifo_join("tx").set_clkdiv_int_frac(4)
            c.set_crc(sender_attached)
            host.sm_init(3, c)
            host.sm_set_pins(3, 1 << LINE, 1 << LINE)
            c = SMConfig.for_program(progs["crc_check"])
            c.set_set_pins(R.VPIN_CRC_LSB, 3).set_in_pins(LINE).set_jmp_pin(R.VPIN_CRC_OK)
            c.set_in_shift(True, True, 32).set_clkdiv_int_frac(4)
            c.set_crc(not sender_attached)
            host.sm_init(2, c)
            bus.write(R.IRQ, 0xFF)

        def words(v):
            return [sum(v[i + k] << k for k in range(min(32, len(v) - i))) for i in range(0, len(v), 32)]

        # the sender, attached: the host gives it the data only
        setup(True)
        bus.write_stream(R.sm_reg(3, R.SM_TXF), [len(bits) - 2] + words(bits))
        marks.append(len(wave))
        host.set_enabled(1 << 3)
        bus.idle(BIT * (len(packet) + 4))
        marks.append(len(wave))
        assert bus.read(R.CRC_CTRL) >> 16 == 0           # the program switched the unit off again

        # the receiver, attached; the sender now takes all the bits from its FIFO
        for flip in (None, 5, 70):
            bad = list(packet)
            if flip is not None:
                bad[flip] ^= 1
            setup(False)
            bus.write_stream(R.sm_reg(3, R.SM_TXF), [len(bits) - 2] + words(bad))
            host.put(2, len(packet) - 1)
            host.enable_in_sync(0b1100)
            bus.idle(BIT * (len(packet) + 8))
            got = [host.get(2) for _ in range(3)]
            seen.append((flip, bus.read(R.IRQ), got == words(bad[:64]) + [words(bad[64:])[0] << 16]))
        assert bus.read(R.FDEBUG) & 0x0F0F0F0F == 0      # nothing stalled on a full or lost in an over-full FIFO
    await bridge(body)()
    line = wave[marks[0]:marks[1]]
    edge = next(i for i in range(1, len(line)) if line[i - 1] == 1 and line[i] == 0)
    assert [line[edge + BIT * (k + 1) + BIT // 2] for k in range(len(packet))] == packet
    assert seen == [(None, 0b01, True), (5, 0b10, True), (70, 0b10, True)], seen


@cocotb.test()
async def usb_control_read(dut):
    """A low-speed USB device on the chip's pins (sw/examples/usb_device.pio
    and its driver, loaded over SPI). A host written from the specification,
    with its clock a quarter of a percent off, does one control read on
    uio[2] and uio[3]: SETUP and the request, IN until the answer comes, its
    ACK, the status stage. The four state machines answer the bus by
    themselves; the driver on SPI only reads the request and queues the
    answer, at its own pace."""
    from mimic import peers_usb
    from mimic.drivers.usb_device import UsbDevice
    spi, bus, host = await start(dut)
    DP, ADDR = 2, 0x5A
    request = [0x80, 0x06, 0x00, 0x01, 0x00, 0x00, 0x12, 0x00]          # GET_DESCRIPTOR(device)
    answer = [0x12, 0x01, 0x10, 0x01, 0x00, 0x00, 0x00, 0x08]
    log, got, state = [], [], {"on": False}
    usb = peers_usb.Host(peers_usb.control_read(log, request, ADDR, max_in=40), 16 * 1.0025)

    async def wires():
        while True:
            await RisingEdge(dut.clk)
            oe, out = int(dut.uio_oe.value), int(dut.uio_out.value)
            dev = [(out >> p) & 1 if (oe >> p) & 1 else None for p in (DP, DP + 1)]
            driven = dev[0] is not None or dev[1] is not None
            p, m = (0, 1)
            if state["on"]:
                p, m = usb.clock((dev[0] or 0, dev[1] or 0) if driven else None)
            p = dev[0] if dev[0] is not None else p
            m = dev[1] if dev[1] is not None else m
            dut.uio_in.value = (p << DP) | (m << (DP + 1))
    cocotb.start_soon(wires())

    def body():
        from mimic.asm import assemble
        dev = UsbDevice(host, assemble((EXAMPLES / "usb_device.pio").read_text()), DP, clk_hz=24e6, addr=ADDR)
        state["on"] = True
        for _ in range(400):
            r = dev.request()
            if r is not None:
                got.append(r)
                if r[0] == "SETUP":
                    dev.queue("DATA1", bytes(answer))
            if usb.done:
                break
            bus.idle(200)
        r = dev.request()
        if r is not None:
            got.append(r)
    await bridge(body)()
    assert usb.done, "the host did not get through its transfer"
    assert got == [("SETUP", bytes(request)), ("OUT", b"")], got
    answers = [a for _, a in log]
    ack, nak = peers_usb.handshake("ACK"), peers_usb.handshake("NAK")
    assert answers[0] == ack and answers[-1] == ack, log
    assert answers[-2] == peers_usb.data("DATA1", answer), log
    assert answers[1:-2] == [nak] * (len(answers) - 3) and len(answers) >= 4, log
    assert all(2.0 <= t <= 6.5 for t in usb.turnaround), usb.turnaround


@cocotb.test()
async def ethernet_frame(dut):
    """A 10BASE-T frame, loaded over SPI into the four machines' linked
    FIFOs and sent in one burst at two clocks a bit on uio[4] (TD+) and
    uio[5] (TD-): Manchester from the line coder, CRC-32 from the unit.
    Before and after it, link pulses: TD+ high for one bit time whenever
    the wait for a frame has lasted 2^12 clocks (2^18 on a real cable),
    from the stall watchdog."""
    import zlib
    from mimic.asm import assemble
    from mimic.drivers.ethernet import EthernetTx
    spi, bus, host = await start(dut)
    wave = []

    async def watch():
        while True:
            await RisingEdge(dut.clk)
            try:
                o, e = int(dut.uio_out.value), int(dut.uio_oe.value)
            except ValueError:
                continue
            wave.append(((o >> 4) & 1, (o >> 5) & 1, (e >> 4) & 3 == 3))
            beside.append(((o >> 6) & 1, (e >> 6) & 1))
    cocotb.start_soon(watch())
    frame = bytes.fromhex("ffffffffffff 02004d696d63 0800") + bytes((5 * i + 1) & 0xFF for i in range(59))
    sent, beside, since = [], [], []

    def body():
        host.sm_set_pins(0, 1 << 6, 1 << 6)              # the pad beside the pair, driven high:
        host.sm_set_pindirs(0, 1 << 6, 1 << 6)           # the coder writes two pads, not three
        bus.idle(10)
        since.append(len(beside))
        eth = EthernetTx(host, assemble((EXAMPLES / "ethernet_tx.pio").read_text()), 4, pulse_log2=12)
        bus.idle(5000)
        sent.append(eth.send(frame))
        bus.idle(2 * (64 + 8 * len(frame) + 32) + 9000)
    await bridge(body)()
    assert set(beside[since[0]:]) == {(1, 1)}, "the pad beside the pair moved"
    start_at = next(i for i, (p, n, d) in enumerate(wave) if d and p != n and wave[i + 2][2])
    pulses = [i for i in range(1, len(wave) - 2)
              if not wave[i - 1][2] and wave[i] == wave[i + 1] == (1, 0, True) and not wave[i + 2][2]]
    assert any(i < start_at for i in pulses) and sum(i > start_at for i in pulses) >= 2, (pulses, start_at)
    assert all(4096 <= b - a <= 4104 for a, b in zip(pulses, pulses[1:]) if not a < start_at < b), pulses
    bits, i = [], start_at
    while True:
        (p0, n0, d0), (p1, n1, d1) = wave[i], wave[i + 1]
        if not (d0 and d1 and p0 != n0 and p1 != n1 and p0 != p1):
            break
        bits.append(p1)
        i += 2
    assert all(s == (1, 0, True) for s in wave[i:i + 6]), wave[i:i + 8]       # end of frame: TD+ high
    assert not wave[i + 8][2]                                                # then released
    got = bytes(sum(b << k for k, b in enumerate(bits[j:j + 8])) for j in range(0, len(bits), 8))
    assert got[:8] == bytes([0x55] * 7 + [0xD5])
    assert got[8:-4] == sent[0] == frame
    assert got[-4:] == zlib.crc32(frame).to_bytes(4, "little")



async def can_wires(dut, other, txd, rxd):
    """A bus shared with one other node. The transceiver pulls TXD up."""
    level = 1
    while True:
        await RisingEdge(dut.clk)
        try:
            oe, out = int(dut.uio_oe.value), int(dut.uio_out.value)
        except ValueError:
            continue
        ours = (out >> txd) & 1 if (oe >> txd) & 1 else 1
        level = ours & other.clock(level)
        dut.uio_in.value = (level << rxd) | (ours << txd)


@cocotb.test()
async def can_node(dut):
    """The chip as a CAN node at
    1 Mbit/s on three machines (sw/examples/can.pio: transmitter, receiver,
    arbiter), a transceiver's TXD on uio[4] and RXD on uio[5], and on the
    bus one other node, written from the specification, with its clock a
    fifth of a percent off. Frames go both ways; the stuff bits are the
    chip's in both directions, it checks the CRC of what it hears and
    acknowledges the good frames in the bit after them. A frame with a
    wrong CRC gets no ACK and does not reach the host. Twice both nodes
    start in the same bit: once the chip has the lower identifier and goes
    on, once the higher, and then it leaves the bus, receives the other
    node's frame, and sends its own after it."""
    from mimic import peers_can as can
    from mimic.asm import assemble
    from mimic.drivers.can import CanNode
    spi, bus, host = await start(dut)
    TXD, RXD, BIT = 4, 5, 24
    other = can.Node(BIT * 1.002)
    cocotb.start_soon(can_wires(dut, other, TXD, RXD))
    theirs = [(0x000, b""), (0x7FF, bytes([0xFF] * 8)), (0x155, b"\x00\x00\x00\x1f"), (0x2AA, b"Mimic"), (0x2AB, b"wins")]
    ours = [(0x123, b"\x01\x02\x03"), (0x000, bytes(8)), (0x2A9, b"\xff"), (0x2AC, b"waits")]
    got, state = [], {}

    def body():
        node = CanNode(host, assemble((EXAMPLES / "can.pio").read_text()), TXD, RXD, clk_hz=24e6, bitrate=1e6)
        bus.idle(BIT * 10)

        def spend(bits):
            for _ in range(bits // 30):
                bus.idle(BIT * 30)
                got.extend(node.poll())
        other.send(*theirs[0])                          # each alone on the bus
        spend(120)
        node.send(*ours[0])
        spend(150)
        other.send(*theirs[1])                          # theirs, a bad one of theirs, ours
        other.send_levels(can.frame_bad_crc(0x3C3, b"bad"))
        node.send(*ours[1])
        spend(600)
        for mine, yours in ((ours[2], theirs[3]), (ours[3], theirs[4])):
            other.send(*theirs[1])                      # while this long one is on the bus, both get a frame ready,
            other.send(*yours)                          # so they start in the same bit when it ends:
            node.send(*mine)                            # first ours has the lower identifier, then theirs
            got.extend(node.poll())
            spend(600)
        state.update(acked=node.tx.acked, lost=node.tx.lost, own=node.rx.own, bad=node.rx.bad)
    await bridge(body)()
    assert other.errors == [], other.errors
    assert got == [(i, d, False) for i, d in theirs[:2] + [theirs[1], theirs[3], theirs[1], theirs[4]]], got
    assert other.heard == [(i, d, False) for i, d in ours], other.heard
    # `lost` is the only thing here that shows the two nodes started in the same bit. If it is 0 and all else
    # is right, the other node started alone and no fault of the chip is shown: the two starts have only a few
    # clocks of room (flow/reports/can-node-on-gates-2026-12-14.md).
    assert state == {"acked": [True] * 4, "lost": 1, "own": 4, "bad": 1}, state
    assert other.lost >= 1 and other.acked.count(False) == 1 and len(other.acked) == 7, (other.lost, other.acked)


@cocotb.test()
async def ethernet_both_ways(dut):
    """10BASE-T at 40 MHz (a bit is four clocks), both ways. Frames arrive
    on uio[6], on a line that knows nothing of the chip's clock: every edge
    falls where it falls, jittered, with rising edges late against falling
    ones. The chip's Manchester receiver has eight samples of a bit, one on
    each edge of the clock; machine 0 takes the bits, the CRC unit checks
    them, the linked FIFOs hold the frame, and the host reads it over SPI
    afterwards. Machine 3 sends link pulses on uio[4] (TD+) all the while,
    and a frame of its own in between. A good frame in; a frame out; a frame
    in with a wrong CRC, after two link pulses from the far end; a frame
    nobody asked for; and one from a sender whose clock is a thousand parts
    per million fast."""
    import zlib
    from cocotb.utils import get_sim_time
    from mimic.asm import assemble
    from mimic.drivers.ethernet import Ethernet
    from mimic.peers_eth import Cable
    spi, bus, host = await start(dut)
    TD, RD = 4, 6
    scale = 4 * CLK_NS / 100.0                      # the cable's 100 ns bit is four of our clocks
    cable = Cable(seed=11)                          # here only the maker of edges
    wave = []

    async def watch():
        while True:
            await RisingEdge(dut.clk)
            try:
                o, e = int(dut.uio_out.value), int(dut.uio_oe.value)
            except ValueError:
                continue
            wave.append(((o >> TD) & 1, (o >> (TD + 1)) & 1, (e >> TD) & 3 == 3))
    cocotb.start_soon(watch())

    async def play(edges):
        t0 = get_sim_time("ps") - (edges[0][0] - 500.0) * scale * 1000
        for when, level in edges:
            wait = round(t0 + when * scale * 1000 - get_sim_time("ps"))
            if wait > 0:
                await Timer(wait, unit="ps")
            dut.uio_in.value = level << RD

    def put(frame, pulses=0, **how):
        first = len(cable.edges)
        for _ in range(pulses):
            cable.pulse(gap=3000)
        cable.send(frame, **how)
        return cocotb.start_soon(play(cable.edges[first:]))

    def frame_of(n, k):
        return bytes.fromhex("02004d696d63 0200c0ffee01 0800") + bytes((k * i + 3 * k + 1) & 0xFF for i in range(n - 14))
    state = {}

    def setup():
        state["eth"] = Ethernet(host, assemble((EXAMPLES / "ethernet_tx.pio").read_text()),
                                assemble((EXAMPLES / "ethernet_rx.pio").read_text()), TD, RD, pulse_log2=12)
        state["eth"].listen()

    def take():
        for _ in range(60):
            got = state["eth"].poll()
            if got is not None:
                return got
            bus.idle(300)

    def answer(frame):
        eth = state["eth"]
        eth.send(frame)
        while not eth.sent():
            bus.idle(100)
        eth.listen()

    await bridge(setup)()
    a, b, c, d, ours = frame_of(60, 5), frame_of(77, 7), frame_of(98, 11), frame_of(100, 13), frame_of(104, 3)

    await put(a, jitter=6, distortion=6)
    assert await bridge(take)() == (a, True)
    mark = len(wave)
    await bridge(answer)(ours)
    sent_until = len(wave)

    await put(b, pulses=2, crc=b"oops", jitter=4)   # two link pulses, then a frame with a wrong CRC
    assert await bridge(take)() == (b, False)

    await put(c)                                    # the host has not asked: this one goes by
    await bridge(state["eth"].listen)()
    await put(d, bit_ns=99.9, jitter=4, distortion=4)
    assert await bridge(take)() == (d, True)

    # what the chip sent: link pulses, 2^12 ticks of two clocks apart, and one frame
    bursts, i = [], 0
    while i < len(wave):
        if wave[i][2]:
            j = i
            while j < len(wave) and wave[j][2]:
                j += 1
            bursts.append((i, [w[:2] for w in wave[i:j]]))
            i = j
        else:
            i += 1
    frames = [(at, lv) for at, lv in bursts if len(lv) > 4]
    pulses = [at for at, lv in bursts if lv == [(1, 0)] * 4]
    assert len(frames) == 1 and len(pulses) == len(bursts) - 1 and len(pulses) >= 6, (len(frames), len(pulses))
    at, lv = frames[0]
    assert mark < at < sent_until
    assert all(q - p == 2 * (4096 + 7) for p, q in zip(pulses, pulses[1:]) if not p < at < q), pulses[:6]
    bits, i = [], 2                                 # (low and low for a tick, then the preamble)
    while i + 4 <= len(lv):
        h = lv[i:i + 4]
        if not (h[0] == h[1] and h[2] == h[3] and h[0][0] != h[0][1] and h[2][0] != h[2][1] and h[0][0] != h[2][0]):
            break
        bits.append(h[2][0])
        i += 4
    assert lv[i:] == [(1, 0)] * 12 + [(0, 0)] * 2, lv[i:]
    got = bytes(sum(v << k for k, v in enumerate(bits[j:j + 8])) for j in range(0, len(bits), 8))
    assert got == bytes([0x55] * 7 + [0xD5]) + ours + zlib.crc32(ours).to_bytes(4, "little")


@cocotb.test()
async def spi_target_and_controller(dut):
    """The chip as an SPI target, talking to an SPI controller that is the
    chip as well: machine 0 runs spi_target, machine 1 the two-instruction
    controller of spi_mode0.pio, and the internal loopback is the four
    wires. Bytes go both ways in each transfer; nothing outside the chip
    takes part but the host that fills and empties the FIFOs."""
    from mimic.asm import assemble
    from mimic.drivers.spi_target import SpiTarget
    spi, bus, host = await start(dut)
    mosi, sck, cs, miso = 0, 1, 2, 3
    seen = []

    def body():
        bus.write(R.SYSCFG, 1 << R.SYSCFG_LOOPBACK_LSB)
        t = SpiTarget(host, 0, assemble((EXAMPLES / "spi_target.pio").read_text())["spi_target"], mosi, miso)
        ctl = example("spi_mode0")
        host.load_program(ctl, 1)
        c = SMConfig.for_program(ctl)
        c.set_out_shift(False, True, 8).set_in_shift(False, True, 8)
        c.set_out_pins(mosi, 1).set_in_pins(miso).set_sideset_pins(sck).set_set_pins(cs, 1)
        c.set_clkdiv_int_frac(4)                            # sixteen clocks per SPI clock
        host.sm_init(1, c)
        host.sm_set_pins(1, 1 << cs, 1 << cs)               # chip select high ...
        host.sm_set_pindirs(1, (1 << mosi) | (1 << sck) | (1 << cs), (1 << mosi) | (1 << sck) | (1 << cs))
        host.set_enabled(0b11)
        bus.idle(40)
        for k in range(3):
            out, back = bytes([0x30 + k, 0xC5 ^ k, k]), bytes([0x0F | k << 4, 0x80 + k, 0x7E - k])
            t.queue(back)
            host.sm_set_pins(1, 0, 1 << cs)                 # ... low for a transfer
            bus.idle(40)
            got = bytearray()
            for byte in out:
                host.put_blocking(1, byte << 24)
                got.append(host.get_blocking(1) & 0xFF)
            host.sm_set_pins(1, 1 << cs, 1 << cs)
            bus.idle(40)
            seen.append((bytes(got), back, t.received(), out))
    await bridge(body)()
    assert len(seen) == 3
    for got, back, heard, out in seen:
        assert got == back and heard == out, (got, back, heard, out)


class I2CWires:
    """Two wires with pull-ups between the chip's pads uio[0] (SDA) and
    uio[1] (SCL) and an I2C controller written here from the protocol: each
    wire is low if either side pulls it low. A hundred and twenty-eight
    clocks to an SCL period."""

    def __init__(self, dut, half=64):
        self.dut, self.n = dut, half
        self.sda = self.scl = 1                 # what the controller does to each wire: 1 lets it go
        self.wire = (1, 1)

    async def run(self):
        while True:
            await FallingEdge(self.dut.clk)
            out, oe = int(self.dut.uio_out.value), int(self.dut.uio_oe.value)
            sda = self.sda & (out | ~oe) & 1
            scl = self.scl & ((out | ~oe) >> 1) & 1
            self.wire = (sda, scl)
            self.dut.uio_in.value = sda | (scl << 1)

    async def half(self):
        await ClockCycles(self.dut.clk, self.n)

    async def begin(self):                      # START: SDA falls while SCL is high
        self.sda = 0
        await self.half()
        self.scl = 0
        await self.half()

    async def end(self):                        # STOP: SDA rises while SCL is high
        self.sda = 0
        await self.half()
        self.scl = 1
        await self.half()
        self.sda = 1
        await self.half()

    async def bit(self, value):
        """One clock: put `value` on SDA (1 lets it go, to read), return what the wire carried."""
        self.sda = value
        await self.half()
        self.scl = 1
        await self.half()
        got = self.wire[0]
        self.scl = 0
        return got

    async def write(self, byte):
        """A byte, most significant bit first. True if it was acknowledged."""
        for k in range(7, -1, -1):
            await self.bit((byte >> k) & 1)
        return await self.bit(1) == 0

    async def read(self, ack):
        byte = 0
        for _ in range(8):
            byte = (byte << 1) | await self.bit(1)
        await self.bit(0 if ack else 1)
        return byte


@cocotb.test()
async def i2c_target(dut):
    """The chip as an I2C target at address 0x3A (three machines running
    i2c_target.pio) on two open-drain wires, uio[0] and uio[1], with a
    controller written from the protocol on the other end. Bytes written
    to it, an address that is not its own, bytes read from it."""
    from mimic.asm import assemble
    from mimic.drivers.i2c_target import I2CTarget
    spi, bus, host = await start(dut)
    w = I2CWires(dut)
    cocotb.start_soon(w.run())
    await ClockCycles(dut.clk, 4)
    progs = assemble((EXAMPLES / "i2c_target.pio").read_text())
    target = await bridge(lambda: I2CTarget(host, progs, 0, 0x3A))()
    await ClockCycles(dut.clk, 200)

    await w.begin()                                               # a write of three bytes
    acks = [await w.write(0x3A << 1)]
    for byte in (0x12, 0x00, 0xA5):
        acks.append(await w.write(byte))
    await w.end()
    assert acks == [True] * 4, acks
    heard = await bridge(lambda: (target.received(), target.stopped()))()
    assert heard == (b"\x12\x00\xa5", True), heard

    await w.begin()                                               # somebody else's address
    theirs = await w.write(0x3B << 1)
    await w.end()
    assert theirs is False

    await bridge(lambda: target.queue(b"\x81\x7e"))()
    await w.begin()                                               # a read of two bytes
    assert await w.write((0x3A << 1) | 1)
    got = [await w.read(True), await w.read(False)]
    await w.end()
    assert got == [0x81, 0x7E], [hex(v) for v in got]
    assert await bridge(lambda: target.received())() == b""
