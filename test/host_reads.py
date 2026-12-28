# SPDX-License-Identifier: Apache-2.0
"""A host reads a queue through the pins while something else happens to it.

SPI copies a word before it removes it. These tests let a word arrive, or
another reader take one, in the clocks between. Every word must reach exactly
one reader. Until December 27 a word could vanish in both cases.
"""
import cocotb
from cocotb.triggers import ReadOnly, RisingEdge

from test import R, SMConfig, bridge, start

# 31 words: 31 down to 1. DELAY moves them against the host's clock.
COUNT = """.program count
again:
    mov isr, x [31]
    push block [DELAY]
    jmp x-- more
more:
    jmp !x halt
    jmp again
public halt:
    jmp halt
"""
SHOW = """.program show
.wrap_target
    out pins, 32 [DELAY]
.wrap
"""
RXF0 = R.sm_reg(0, R.SM_RXF)


def feed(bus, host, delay, clkdiv):
    from mimic.asm import assemble
    bus.write(R.CTRL, 0)
    p = assemble(COUNT.replace("DELAY", str(delay)))["count"]
    host.load_program(p, 0)
    c = SMConfig.for_program(p)
    c.set_host_width(8).set_clkdiv_int_frac(clkdiv)
    host.sm_init(0, c)
    bus.write(R.sm_reg(0, R.SM_INSTR), 0xE020 | 31)             # set x, 31
    bus.write(R.FDEBUG, 0xFFFFFFFF)


def each_word_once(*readers):
    seen = sorted((w for words in readers for w in words if w), reverse=True)
    assert seen == list(range(31, 0, -1)), readers


@cocotb.test()
async def the_word_that_follows_an_empty_read(dut):
    spi, bus, host = await start(dut)

    def body():
        for delay in (1, 6, 17):
            feed(bus, host, delay, 2)
            host.enable_in_sync(1)
            each_word_once([w & 255 for w in bus.read_stream(RXF0, 60)])
            assert bus.read(R.FDEBUG) >> R.FDEBUG_RXUNDER_LSB & 1       # and the empty reads are reported
    await bridge(body)()


@cocotb.test()
async def a_linked_machine_reads_too(dut):
    spi, bus, host = await start(dut)
    shown = []

    async def watch():
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            v = dut.uio_out.value
            if v.is_resolvable and (int(v) & 31) != (shown[-1] if shown else 0):
                shown.append(int(v) & 31)
    cocotb.start_soon(watch())

    def body():
        from mimic.asm import assemble
        for delay in (16, 22, 28):
            feed(bus, host, 0, 1)
            p = assemble(SHOW.replace("DELAY", str(delay)))["show"]
            host.load_program(p, 1)
            c = SMConfig.for_program(p)
            c.set_clkdiv_int_frac(5).set_out_pins(0, 5).set_out_shift(True, True, 32).set_tx_link()
            host.sm_init(1, c)
            host.sm_set_pindirs(1, 31, 31)
            host.sm_set_pins(1, 0, 31)
            shown.clear()
            host.enable_in_sync(0b11)
            read = [w & 255 for w in bus.read_stream(RXF0, 24)]
            bus.idle(6000)                                      # machine 1 takes what is left
            assert any(read) and any(shown)
            each_word_once(read, shown)
    await bridge(body)()

