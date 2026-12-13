# SPDX-License-Identifier: Apache-2.0
"""The four hardware changes of December 12 at work in the same clocks, at
the register bus: a program writing the store at the address the host's
pointer is at while another machine swaps pages; a host write waiting
for the sequencer at each of its three clocks while that goes on; a
second access taking a waiting write's place; a reset around the clock a
write is made; and a restart of the stream in the clock a word goes into
the memory. Model and Verilog are compared at every step.

Written by the second AI tool (pull request 63), which was given the
register page and asked to test the changes against each other.

    make -C verif/lockstep MODULE=window_bus COCOTB_TEST_MODULES=window_bus
"""
import cocotb

from mimic import regs as R
from mimic.asm import assemble_one
from test_lockstep import start, u

ONCE = assemble_one("""
.program once
    pull block
    mov isr, osr
    push block
halt:
    jmp halt
""")
STREAM = 0xd4000000  # SM1, RUN | LOOK | WRITES
OLD, NEW = 0x1234, 0xabcd
MATCH = 0x00030001
OFF = 1 << R.SYSCFG_HOSTFILT_OFF_LSB


async def collision(ls, address=2):
    """Return just after page word 0 entered the sequencer. Both the page
    and the program want the memory, and the pointer already has OLD."""
    await ls.reset()
    await ls.write(R.STORE_PTR, 0)
    for i in range(32):
        await ls.step()
        await ls.write(R.STORE_DATA, OLD if i == address else 0xe000 + i)
    await ls.step()
    if address >= 32:
        await ls.write(R.STORE_PTR, address)
        await ls.step()
        await ls.write(R.STORE_DATA, OLD)
        await ls.step()
    await ls.write(R.IMEM_PTR, 0x200)
    for word in ONCE.instructions:
        await ls.write(R.IMEM_DATA, word)
        await ls.step()
        await ls.step()
    await ls.write(R.INPUT_SYNC_BYPASS, 3)
    await ls.write(R.STREAM_RX, STREAM)
    await ls.write(R.sm_reg(1, R.SM_TXF), (1 << 26) | (address << 16) | NEW)
    await ls.write(R.CTRL, 2)
    await ls.step()                       # pull
    await ls.step()                       # mov
    await ls.write(R.PAGE_LOAD, 0)         # push
    await ls.write(R.STORE_PTR, address)   # take RX and fetch page word 0
    await ls.step()                       # read ahead beats the addressed write
    m = ls.model
    assert m.ew == 2 and m.rx.wr and m.rx.addr == m.ptr == address
    assert m.ahead == m.mem[address] == OLD


@cocotb.test()
async def replay_and_refill(dut):
    """Word 1 was fetched before the write, word 2 will be fetched after.
    Also try an unrelated address at the pointer wrap."""
    ls = await start(dut)
    m = ls.model
    for address in (1, 2, 1023):
        for reg, value in ((R.PIN_MATCH, MATCH), (R.SYSCFG, OFF)):
            for delay in (0, 1, 2):
                await collision(ls, address)
                for t in range(7):
                    bus = ("w", reg, value) if t == 2-delay else None
                    pads = 1 if t in (3, 4, 6) else 3
                    await ls.step(pads, bus, peek=R.PINS)
                    assert bool(m.wait) == (2-delay <= t < 2)
                    assert (m.sw_stage == 1 and m.sw_addr == reg) == (t == 2)
                    assert m.mem[address] == (OLD if t == 0 else NEW)
                    assert m.refill == (t == 1)
                    assert m.ahead == (OLD if t < 2 else NEW)
                    assert m.pin_match == (MATCH if reg == R.PIN_MATCH and t >= 3 else 0)
                    assert m.match_q == (reg == R.PIN_MATCH and t in (4, 6))
                    assert m.syscfg == (OFF if reg == R.SYSCFG and t >= 3 else 0)
                    assert u(dut.dut.hostfilt) == (m.syscfg == 0)
                assert await ls.read(R.STORE_DATA) == NEW
                assert await ls.read(R.STORE_PTR) == (address + 1) % 1024
                assert await ls.read(R.STREAM_RX) == STREAM | address
                assert await ls.read(R.FLEVEL) == 0  # no reply to a write
                for _ in range(105):
                    await ls.step()
                assert await ls.read(R.PAGE_LOAD) == 0 and m.swaps == 1
                page = [0xe000 + i for i in range(32)]
                if address < 32:
                    page[address] = OLD if address == 1 else NEW
                assert m.imem[0] == page
                assert u(dut.dut.g_sm[0].mem) == sum(w << (16*i) for i, w in enumerate(page))


@cocotb.test()
async def change_filter_while_match_waits(dut):
    ls = await start(dut)
    await collision(ls)
    await ls.write(R.PIN_MATCH, MATCH)
    assert ls.model.wait == (R.PIN_MATCH, MATCH)
    await ls.write(R.SYSCFG, OFF)  # replaces the pending write, also has to wait
    assert ls.model.wait == (R.SYSCFG, OFF) and ls.model.refill
    for t in range(6):
        await ls.step(1)
        assert u(dut.dut.hostfilt) == (t == 0)
        assert not ls.model.match_q
    assert await ls.read(R.PIN_MATCH) == 0
    assert await ls.read(R.SYSCFG) == OFF
    assert await ls.read(R.STORE_DATA) == NEW


@cocotb.test()
async def reset_either_side_of_store_write(dut):
    ls = await start(dut)
    for reg, value in ((R.PIN_MATCH, MATCH), (R.SYSCFG, OFF)):
        for elapsed in range(5):
            await collision(ls)
            await ls.write(reg, value)
            assert ls.model.wait and ls.model.rx.wr
            for _ in range(elapsed):
                await ls.step(1)
            await ls.reset()
            for addr in (R.PAGE_LOAD, R.STREAM_RX, R.SYSCFG, R.PIN_MATCH):
                assert await ls.read(addr) == 0
            assert u(dut.dut.hostfilt) and not ls.model.match_q
            await ls.write(R.STORE_PTR, 2)
            await ls.step()
            assert await ls.read(R.STORE_DATA) == (NEW if elapsed else OLD)


@cocotb.test()
async def restart_on_commit_boundary(dut):
    """Characterize 'has in hand' in docs/registers.md. A restart drops
    the word on dequeue or while blocked, but cannot undo a write to SRAM
    on that very edge. Both implementations make this distinction."""
    ls = await start(dut)
    stream = 0xc4000000  # SM0
    instr = R.sm_reg(0, R.SM_INSTR)
    for when in ("dequeue", "blocked", "commit"):
        await ls.reset()
        await ls.write(R.STORE_PTR, 1023)
        await ls.step()
        await ls.write(R.STORE_DATA, OLD)
        await ls.step()
        await ls.write(R.PIN_MATCH, 1 << 16)
        await ls.write(instr, 0xa0cb)  # mov isr, ~null: address 1023, data 0xffff
        await ls.write(instr, 0x8020)  # push block
        await ls.write(R.STREAM_RX, stream)  # push executes
        if when != "dequeue":
            if when == "blocked":
                await ls.write(R.STORE_PTR, 1023)  # read ahead will take the port
            else:
                await ls.step()
            assert ls.model.rx.wr
        await ls.write(R.STREAM_RX, stream)
        await ls.step()
        assert ls.model.match_q and not ls.model.rx.have
        assert await ls.read(R.FLEVEL) == 0
        await ls.write(R.STORE_PTR, 1023)
        await ls.step()
        expected = 0xffff if when == "commit" else OLD
        assert await ls.read(R.STORE_DATA) == ls.model.mem[1023] == expected


@cocotb.test()
async def host_store_replaces_waiting_config(dut):
    """The page must get the host word even though the program wins
    the last write to the same location."""
    ls = await start(dut)
    m = ls.model
    await collision(ls)
    await ls.write(R.SYSCFG, OFF)
    assert m.wait and m.rx.wr
    await ls.write(R.STORE_DATA, 0x6135)
    assert not m.wait and m.mem[2] == 0x6135 and m.rx.wr
    await ls.step()  # host read ahead at 3
    assert m.ahead == 0xe003 and m.rx.wr
    await ls.step()  # page fetch beats the program write
    assert m.pg_data == 0x6135 and m.rx.wr
    await ls.step()
    assert not m.rx.wr and m.mem[2] == NEW
    await ls.write(R.STORE_PTR, 2)
    await ls.step()
    assert await ls.read(R.STORE_DATA) == NEW
    assert await ls.read(R.SYSCFG) == 0
    assert m.imem[0][2] == (u(dut.dut.g_sm[0].mem) >> 32) & 0xffff == 0x6135
