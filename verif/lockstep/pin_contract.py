"""The pin comparator (PIN_MATCH, input pin 26) held to what docs/registers.md
says, clock by clock, on the Verilog beside the model, with a driver of its
own and none of the lockstep bench's machinery:

  - the register: reset, what reads back and when, each of the 16 pads alone
    with every other pad disagreeing, switching it off while pin 26 is high;
  - pads that reach the comparison at different ages (one with its
    synchroniser bypassed), and pads in loopback;
  - four machines answering one combination together, and how short a
    strobe they still answer;
  - pin 26 as an input beside the CRC unit's SET at the same number.

    make lockstep MODULE=pin_contract [STORAGE=latch]

Written by a second AI tool in its review of the branch that brought the
comparator in (docs/ai-usage-log.md, December 12); unchanged but for this
header. All four tests passed when it wrote them: the comparator had no
fault. (The fault that review did find was elsewhere, in the store.)
"""
from pathlib import Path

import cocotb
from cocotb.triggers import Timer

from mimic.asm import assemble_one
from mimic.host import Host, SMConfig
from mimic.model import Mimic


class Driver:
    """Sample the register bus before the edge and outputs after the edge."""

    def __init__(self, dut):
        self.dut = dut
        self.model = Mimic()
        self.started = False

    async def cycle(self, pads=0, addr=0x0D, data=None, reset=False):
        d = self.dut
        d.clk.value = 0
        d.rst_n.value = int(not reset)
        d.pads_in.value = pads
        d.bus_we.value = int(data is not None)
        d.bus_re.value = int(data is None)
        d.bus_addr.value = addr
        d.bus_wdata.value = data or 0
        await Timer(5, unit="ns")
        if reset:
            self.model.reset()
            if addr == 0x0D and self.started:
                # Asynchronous reset must clear the match before the next edge.
                assert int(d.bus_rdata.value[26]) == 0
        else:
            bus = ("r", addr) if data is None else ("w", addr, data)
            result = self.model.step(pads, bus)
            if data is None:
                assert int(d.bus_rdata.value) == result, (hex(addr), hex(result))
        self.started = True
        d.clk.value = 1
        await Timer(5, unit="ns")
        assert int(d.pads_out.value) == self.model.pads_out
        return None if reset or data is not None else result

    async def configure(self, addr, data):
        await self.cycle(addr=addr, data=data)
        await self.cycle()
        await self.cycle()

    async def match(self, pads=0):
        return ((await self.cycle(pads)) >> 26) & 1


@cocotb.test()
async def register_edges(dut):
    b = Driver(dut)
    await b.cycle(reset=True)
    assert await b.cycle(addr=0x60) == 0
    await b.configure(6, 0xFFFF)
    previous = 0
    for i in range(16):
        bit = 1 << i
        # All unselected bits disagree. Toggle only the selected pad.
        for levels in (0xFFFF, 0):
            word = bit << 16 | levels
            await b.cycle(addr=0x60, data=word)
            assert await b.cycle(addr=0x60) == previous
            assert await b.cycle(addr=0x60) == word
            previous = word
            good = bit if levels else 0xFFFF ^ bit
            await b.match(good)
            assert await b.match(good ^ bit) == 1
            assert await b.match() == 0
    await b.cycle(addr=0x60, data=0xFFFF)
    await b.cycle(addr=0x60, data=0xFFFF0000)
    await b.cycle(addr=6, data=0)
    assert await b.cycle(addr=0x60) == 0xFFFF
    assert await b.cycle(addr=6) == 0xFFFF
    assert await b.match(0xFFFF) == 0
    assert await b.match() == 0
    await b.configure(0x60, 0xFFFF0000)
    assert await b.match() == 1
    # Disable while high. The comparison on the commit edge uses the old word.
    await b.cycle(addr=0x60, data=0)
    assert await b.match() == 1
    assert await b.match() == 1
    assert await b.match() == 0
    await b.configure(0x60, 0xFFFF0000)
    assert await b.match() == 1
    await b.cycle(addr=0x60, data=0xFFFFFFFF)
    await b.cycle(reset=True)
    assert await b.match() == 0
    assert await b.cycle(addr=0x60) == 0


@cocotb.test()
async def mixed_sampling(dut):
    b = Driver(dut)
    await b.cycle(reset=True)
    await b.configure(6, 1)
    await b.configure(0x13, 1)
    await b.configure(0x60, 0x80018001)
    # External 0x8000 never occurs. The upper pad is two clocks older.
    trace = [await b.match(p) for p in [1, 0x8001, 1, 0, 1, 1]]
    assert trace == [0, 0, 0, 0, 1, 0]
    dut._log.info("mixed sampling pin 26=%s", trace)
    await b.configure(0x0C, 1)
    await b.configure(0x11, 0x8000)
    await b.configure(0x12, 1)
    assert await b.match(1) == 1


@cocotb.test()
async def shared_response(dut):
    b = Driver(dut)
    await b.cycle(reset=True)
    program = assemble_one((Path(__file__).resolve().parents[2] /
                            "sw/examples/address_match.pio").read_text())
    writes = []

    class Setup:
        def write(self, addr, data):
            writes.append((addr, data))

    host = Host(Setup())
    host.load_program(program)
    for sm in range(4):
        cfg = SMConfig.for_program(program)
        cfg.set_in_pins(26)
        cfg.set_set_pins(sm, 1)
        host.sm_init(sm, cfg)
        host.sm_exec(sm, 0xE081)  # SET PINDIRS, 1
    host.pin_match({7: 1, 6: 0, 5: 1, 4: 1, 3: 0})
    host.enable_in_sync(15)
    for addr, data in writes:
        await b.configure(addr, data)
    for length in (6, 1, 2):
        response = []
        for p in [0xB0] * length + [0xB8] * 8:
            await b.cycle(p)
            assert int(dut.pads_oe.value) & 15 == 15
            response.append(b.model.pads_out & 15)
        dut._log.info("strobe=%d response=%s", length, response)
        # WAIT and SET consume separate clocks, so the minimum pulse is two.
        width = max(2, length)
        assert response == [0] * 4 + [15] * width + [0] * (4 + length - width)


@cocotb.test()
async def crc_set_is_independent(dut):
    b = Driver(dut)
    await b.cycle(reset=True)
    cfg = SMConfig()
    cfg.set_set_pins(26, 1)
    cfg.set_crc(True)
    await b.configure(0x25, cfg.pinctrl)
    await b.configure(0x28, cfg.extctrl)
    await b.configure(6, 1)
    await b.configure(0x60, 0x10001)
    for crc_set in (1, 0):
        await b.cycle(addr=0x24, data=0xE000 | crc_set)  # SET PINS
        for pad in (1, 0):
            await b.cycle(pad)
            assert await b.match(pad) == pad
            assert ((await b.cycle(pad, 0x18)) >> 18) & 1 == crc_set
