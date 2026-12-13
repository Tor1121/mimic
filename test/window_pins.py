# SPDX-License-Identifier: Apache-2.0
"""The four hardware changes of December 12 at work together, through the
pins: SPI traffic during page swaps and a program's writes to the store,
the spike filter switched while a write waits, a machine answering to
pin 26, spikes on SCK and chip select, the fastest writes on four lines,
and a reset with a write outstanding. Written by the second AI tool
(pull request 63). It looks at signals inside the chip, so it runs on
the Verilog only:

    make -C test COCOTB_TEST_MODULES=window_pins

Drive only external pins. Check the decoded accesses against the intended
frames, then use their exact timing to step MimicStore. Also send the same
transactions to Sim's SPI port for independent end-to-end readback. That
port models neither individual bad samples nor exact inter-word timing.
"""
import cocotb
from cocotb.triggers import FallingEdge

from filter_frames import CSN, SCK, start
from mimic import regs as R
from mimic.asm import assemble_one
from mimic.sim import Sim
from mimic.store import MimicStore

OFF = 1 << R.SYSCFG_HOSTFILT_OFF_LSB
QUAD = 1 << R.SYSCFG_HOSTNIB_W_LSB
BYTE_FIFO = R.sm_reg(2, R.SM_TXF)
MATCH = 0x00030001
PTR, DATA = 101, 0xa537


def u(signal):
    return int(signal.value)


class Pins:
    def __init__(self, dut):
        self.dut = dut
        self.core = dut.user_project.u_core
        self.m = MimicStore()
        self.sim = Sim(spi=True, write_clk_per_bit=4)
        self.accesses = []
        self.accepted = []
        self.overlap = set()

    async def clocks(self, ui, count):
        c, m = self.core, self.m
        self.dut.ui_in.value = ui
        for _ in range(count):
            bus = None
            if u(c.h_we):
                bus = ("w", u(c.h_addr), u(c.h_wdata))
            elif u(c.h_re):
                bus = ("r", u(c.h_addr))
            if bus:
                self.accesses.append((m.cycle, bus, m.ew))
            commit = u(c.u_store.f_rx) and u(c.u_store.rx_wr)
            if commit:
                assert (u(c.u_store.m_addr), u(c.u_store.m_din)) == (PTR, DATA)
                if m.wait and m.hold and m.ptr == PTR:
                    self.overlap.add(m.wait[0])
            m.step(ui << 8 | self.sim.pads_in, bus)
            assert commit == ("macro: write at an address" in m.did)
            await FallingEdge(self.dut.clk)
            assert u(c.syscfg) == m.syscfg
            assert u(c.hostfilt) == (not m.syscfg & OFF)
            assert u(c.pin_match) == m.pin_match and u(c.match_q) == m.match_q
            assert u(c.u_store.wait_q) == bool(m.wait)
            assert u(c.u_store.hold) == m.hold
            if m.sm_enable and m.ptr == PTR:  # compare only initialized memory
                assert u(c.u_store.ahead) == m.ahead
            assert u(self.dut.uio_out) == m.pads_out & 255
            if u(c.sw_setup) and u(c.sw_addr) in (R.PIN_MATCH, R.SYSCFG):
                self.accepted.append((m.cycle-1, u(c.sw_addr), u(c.sw_data)))

    async def frame(self, addr, words=(), spikes=False, reset_wait=False):
        """Use the fastest legal clock on clean wires. For a noisy frame,
        invert both SCK and CS for just the middle sample of each level."""
        writing = bool(words)
        write_half = 2 if self.sim.model.syscfg & OFF else 3
        half = 5 if spikes else (write_half if writing else 4)
        width = {R.IMEM_DATA: 2, BYTE_FIFO: 1}.get(addr, 4)
        tx = bytes([addr | (128 if writing else 0)])
        tx += b''.join(w.to_bytes(width, 'little') for w in words) if writing else bytes(4)
        self.accesses.clear()
        self.accepted.clear()
        reply = 0
        for index, byte in enumerate(tx):
            bits = 4 if index and addr == BYTE_FIFO else 1
            for shift in range(8-bits, -1, -bits):
                level = ((byte >> shift) & ((1 << bits)-1)) << 2
                for edge in (0, SCK):
                    if spikes:
                        await self.clocks(level | edge, 2)
                        await self.clocks(level | (edge ^ SCK ^ CSN), 1)
                        await self.clocks(level | edge, 2)
                    else:
                        await self.clocks(level | edge, half)
                    if not edge and index and not writing:
                        reply = (reply << 1) | int(self.dut.uo_out.value[3])
        await self.clocks(level, half)
        if reset_wait:
            assert self.accesses[0][1] == ("w", addr, words[0])
            assert self.m.wait == (addr, words[0]), self.accesses
            return
        await self.clocks(CSN, max(half, 3 if addr == R.SYSCFG else 2))
        if not writing:
            assert [bus for _, bus, _ in self.accesses] == [("r", addr)]
            expected = self.sim.bus.read(addr)
            got = int.from_bytes(reply.to_bytes(4, 'big'), 'little')
            assert got == expected, (addr, hex(got), hex(expected))
            return got
        self.sim.bus.write_stream(addr, words)
        repeated = [int.from_bytes(w.to_bytes(width, 'little') * (4//width), 'little') for w in words]
        assert [bus for _, bus, _ in self.accesses] == [("w", addr, w) for w in repeated]
        times = [t for t, _, _ in self.accesses]
        assert all(b-a == 2*half*width*8//bits for a, b in zip(times, times[1:]))
        if addr in (R.SYSCFG, R.PIN_MATCH):
            # The last word may still be waiting at the minimum CS gap.
            await self.clocks(CSN, 4)
            assert self.accepted == [(t+delay, addr, bus[2]) for t, bus, delay in self.accesses]

    async def run_programs(self):
        """SM0 repeatedly swaps, SM1 repeatedly writes the host's pointer,
        SM3 waits for the comparator and answers on pad 4."""
        page = assemble_one(".program swap\n set pins, 0").instructions
        writer = assemble_one("""
.program writer
    pull block
again:
    mov isr, osr
    push block
    jmp again
""").instructions
        responder = assemble_one("""
.program responder
    set pindirs, 16
    wait 1 gpio 26
    set pins, 16
    wait 0 gpio 26
    set pins, 0
    jmp 1
""").instructions
        await self.frame(R.SYSCFG, [OFF])
        await self.frame(R.STORE_DATA, list(page) + [0]*31)
        await self.frame(R.STORE_PTR, [PTR])
        await self.frame(R.STORE_DATA, [0x1234])
        await self.frame(R.STORE_PTR, [PTR])
        for sm, program in ((0, page), (1, writer), (3, responder)):
            await self.frame(R.IMEM_PTR, [1 << (8+sm)])
            await self.frame(R.IMEM_DATA, program)
        await self.frame(R.sm_reg(0, R.SM_PINCTRL), [(5 << 26) | (27 << 5)])
        await self.frame(R.sm_reg(0, R.SM_EXTCTRL), [1 << R.EXTCTRL_PAGES_LSB])
        await self.frame(R.sm_reg(2, R.SM_EXTCTRL), [1 << R.EXTCTRL_HOSTW_LSB])
        await self.frame(R.STREAM_RX, [0xd4000000])
        await self.frame(R.sm_reg(1, R.SM_TXF), [(1 << 26) | (PTR << 16) | DATA])
        await self.frame(R.CTRL, [0xb])
        self.dut.uio_in.value = self.sim.pads_in = 1


@cocotb.test()
async def simultaneous_traffic(dut):
    await start(dut)
    p = Pins(dut)
    await p.run_programs()
    await p.frame(R.PIN_MATCH, [MATCH ^ (i & 1) for i in range(13)])
    assert {delay for _, _, delay in p.accesses} == {0, 1, 2}
    assert await p.frame(R.PIN_MATCH) == MATCH
    assert await p.frame(R.DBG_PADOUT) == 16
    await p.frame(R.SYSCFG, [OFF | QUAD])
    await p.frame(BYTE_FIFO, [0x35, 0xca, 0x81, 0x7e])
    assert await p.frame(R.FLEVEL) & 0xf0000 == 4 << 16
    await p.frame(R.SYSCFG, [0])
    assert p.accesses[0][2] > 0
    await p.frame(R.PIN_MATCH, [MATCH ^ 1], spikes=True)
    assert await p.frame(R.PIN_MATCH, spikes=True) == MATCH ^ 1
    assert await p.frame(R.DBG_PADOUT) == 0
    await p.clocks(CSN, 8)  # move the SYSCFG strobe past the page boundary
    await p.frame(R.SYSCFG, [OFF])
    assert p.accesses[0][2] > 0
    assert await p.frame(R.SYSCFG) == OFF
    assert await p.frame(R.STORE_DATA) == DATA
    assert p.m.swaps > 1 and p.sim.model.swaps > 1
    assert p.overlap == {R.PIN_MATCH, R.SYSCFG}


@cocotb.test()
async def reset_waiting_for_filter(dut):
    await start(dut)
    p = Pins(dut)
    await p.run_programs()
    await p.frame(R.PIN_MATCH, [MATCH])
    assert await p.frame(R.DBG_PADOUT) == 16
    await p.clocks(CSN, 1)  # align the final bit with a busy page word
    await p.frame(R.SYSCFG, [0], reset_wait=True)
    assert p.m.hold and p.m.syscfg == OFF and p.m.match_q
    dut.rst_n.value = 0
    dut.ui_in.value = CSN
    for _ in range(4):
        await FallingEdge(dut.clk)
    p.m.reset()
    p.sim.model.reset()
    dut.rst_n.value = 1
    await p.clocks(CSN, 6)
    for addr in (R.SYSCFG, R.PIN_MATCH, R.PAGE_LOAD, R.STREAM_RX, R.DBG_PADOUT):
        assert await p.frame(addr, spikes=True) == 0
    await p.frame(R.STORE_PTR, [PTR], spikes=True)
    assert await p.frame(R.STORE_DATA) == DATA


@cocotb.test()
async def shortest_fifo_spacing(dut):
    """The manual's sixteen-clock lower bound does not cover this
    combination. One byte on four lines takes two SCK periods."""
    await start(dut)
    p = Pins(dut)
    await p.frame(R.SYSCFG, [OFF | QUAD])
    await p.frame(R.sm_reg(2, R.SM_EXTCTRL), [1 << R.EXTCTRL_HOSTW_LSB])
    times = []

    def trace(cycle, out, oe):
        if len(p.sim.model.fifo[2].tx) > len(times):
            times.append(cycle)

    p.sim.model_bus.trace = trace
    await p.frame(BYTE_FIFO, [0x35, 0xca])
    assert p.accesses[1][0] - p.accesses[0][0] == times[1] - times[0] == 8
    assert list(p.sim.model.fifo[2].tx) == [0x35353535, 0xcacacaca]
    assert await p.frame(R.FLEVEL) == 2 << 16


@cocotb.test()
async def shared_pads_have_independent_input_paths(dut):
    """The spike filter belongs to SPI. As pads 8 and 9, CS and SCK
    still reach PIN_MATCH through the ordinary GPIO input path."""
    await start(dut)
    p = Pins(dut)
    spi = dut.user_project.u_spi
    await p.frame(R.PIN_MATCH, [0x03000200])  # CS low and SCK high
    for bypass in (0, 0x300):
        await p.frame(R.INPUT_SYNC_BYPASS, [bypass])
        for mode in (0, OFF):
            await p.frame(R.SYSCFG, [mode])
            await p.clocks(CSN, 5)
            for t in range(6):
                await p.clocks(SCK if t == 0 else CSN, 1)
                assert u(p.core.match_q) == (t == (0 if bypass else 2))
                assert (u(spi.csn_f), u(spi.sck_f)) == ((0, 1) if mode and t == 2 else (1, 0))
            assert await p.frame(R.ID) == R.ID_VALUE
