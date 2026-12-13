"""Two writers in one clock: who wins. For each pair of sources that can
write the same register, queue, memory word, flag or pin in one clock,
a test that names the winner; model and Verilog are compared at every
step besides.

Written by the second AI tool in an audit of the whole chip (pull request
51), after a host write was found to be dropped when it met a page word.
Changed here: `config_sampling`, which showed two places where the model's
store used a setting a clock sooner than the Verilog, now demands that
they agree (the model is corrected).

    make -C verif/lockstep MODULE=test_collisions COCOTB_TEST_MODULES=test_collisions

Each write or step is one core clock.
"""
import cocotb

from mimic import regs as R
from test_lockstep import start

INSTR = R.sm_reg(0, R.SM_INSTR)
EXT = R.sm_reg(0, R.SM_EXTCTRL)
SHIFT = R.sm_reg(0, R.SM_SHIFTCTRL)
TX = R.sm_reg(0, R.SM_TXF)
RX = R.sm_reg(0, R.SM_RXF)
PUSH, PULL = 0x8020, 0x80a0
WAIT_HIGH = 0x2080
JOIN_TX = 1 << 30
ONE_WORD = 0x80010000
LOOK = 0xc0000000


async def config(ls, addr, data):
    await ls.write(addr, data)
    await ls.step()
    await ls.step()


async def program(ls, i, *words):
    await ls.write(R.IMEM_PTR, 1 << (8 + i))
    for word in words:
        await config(ls, R.IMEM_DATA, word)


@cocotb.test()
async def flags(dut):
    ls = await start(dut)
    m = ls.model
    await ls.write(INSTR, 0xc000)  # irq 0
    await ls.write(R.IRQ, 1)
    assert m.irq == 1
    for clear in (0xc040, 0x20c0):  # irq clear, wait 1 irq
        await ls.write(INSTR, clear)
        await ls.write(R.IRQ_FORCE, 1)
        assert m.last[0].irq_clr == 1 and m.irq == 1
    await program(ls, 0, 0xc000)
    await program(ls, 1, 0x20c0)
    await ls.write(R.CTRL, 3)
    await ls.write(R.CTRL, 0)
    assert m.last[1].irq_clr == m.last[0].irq_set == m.irq == 1

    for instr, bit in ((PULL, 24), (PUSH, 0), (WAIT_HIGH, 28)):
        await ls.reset()
        if instr == PUSH:
            for _ in range(4):
                await ls.write(INSTR, PUSH)
            await ls.step()
        if instr == WAIT_HIGH:
            await config(ls, EXT, 1 << 16)
        await ls.write(INSTR, instr)
        await ls.step()
        await ls.write(R.FDEBUG, 1 << bit)
        assert m.fdebug == 1 << bit
        if instr == WAIT_HIGH:
            assert m.last[0].wdt_fire


@cocotb.test()
async def execution_slot(dut):
    ls = await start(dut)
    m = ls.model
    for instr in (0xa081, 0x60f0, WAIT_HIGH, 0xc020, 0xe723):
        # mov exec,x / out exec,16 / wait / irq wait / set x,3 [7]
        await ls.reset()
        await ls.write(INSTR, instr)
        await ls.write(INSTR, 0xe025)  # set x,5
        s = m.sm[0]
        assert s.exec_valid and s.forced and s.exec_instr == 0xe025
        assert not (s.phase or s.delay or s.wdt_cnt)
        if instr == 0xe723:
            assert s.x == 3
        if instr == 0xc020:
            assert m.irq == 1
        await ls.step()
        assert s.x == 5 and not s.exec_valid

    await ls.reset()
    await config(ls, EXT, (7 << 17) | (1 << 16))
    await ls.write(INSTR, WAIT_HIGH)
    await ls.step()
    await ls.write(INSTR, 0xe025)
    assert m.last[0].wdt_fire and m.sm[0].pc == 7 and m.sm[0].forced

    for instr in (0xa081, 0xc020, 0xe723, 0x4001, PULL):
        await ls.reset()
        await ls.write(TX, 0x1234)
        await ls.write(INSTR, instr)
        await ls.step(1, ("w", R.CTRL, 0x10))
        s = m.sm[0]
        assert not (s.exec_valid or s.phase or s.delay or s.wdt_cnt or s.isr or s.isr_cnt)
        assert s.osr_cnt == 32
        if instr == PULL:
            assert s.osr == 0x1234 and not m.fifo[0].tx
        if instr == 0xe723:
            assert s.x == 3


@cocotb.test()
async def pins(dut):
    ls = await start(dut)
    m = ls.model
    for dirs in (False, True):
        await ls.reset()
        op = 0xe080 if dirs else 0xe000
        await program(ls, 0, op | 3)
        await program(ls, 3, op)
        await config(ls, R.sm_reg(3, R.SM_PINCTRL), 1 << 26)
        await ls.write(R.CTRL, 9)
        await ls.step()
        assert (m.pad_oe if dirs else m.pad_out) == 2

        await ls.reset()
        if dirs:
            await config(ls, R.sm_reg(0, R.SM_EXECCTRL), 1 << 29)
        await config(ls, R.sm_reg(0, R.SM_PINCTRL), (2 << 26) | (1 << 29))
        await ls.write(INSTR, op | 3)  # side 0 overrides bit zero
        await ls.step()
        assert (m.pad_oe if dirs else m.pad_out) == 2


async def virtual(ls, i, base, side=False):
    await config(ls, R.sm_reg(i, R.SM_EXTCTRL), 1 << (12 if base == 24 else 29))
    pins = (3 << 26) | (base << 5)
    if side:
        pins |= (1 << 29) | (base << 10)
    await config(ls, R.sm_reg(i, R.SM_PINCTRL), pins)


@cocotb.test()
async def crc(dut):
    ls = await start(dut)
    m = ls.model
    await virtual(ls, 0, 24, True)
    await ls.write(INSTR, 0xe007)  # side 0 beats SET on EN
    await ls.step()
    assert m.vpin_out == 6
    for owner in (0, 1):
        await ls.reset()
        for i in (0, 1):
            await virtual(ls, i, 24)
            await program(ls, i, 0xe000 if i == owner else 0xe003)
        await ls.write(R.sm_reg(owner, R.SM_INSTR), 0xe001)
        await ls.write(R.CTRL, 3)
        assert m.crc_owner == owner and m.vpin_out == 1
        await ls.step()
        # Only a contender visited after release can acquire this edge.
        assert m.vpin_out == (3 if owner == 0 else 0) and m.crc_owner == 1

    await ls.reset()
    for i in (0, 1):
        await virtual(ls, i, 24)
        await program(ls, i, 0xe002 if not i else 0xe004)
    await ls.write(R.CTRL, 3)
    await ls.step()
    assert m.vpin_out == 4  # disabled, higher index wins

    await ls.reset()
    await virtual(ls, 0, 24)
    await config(ls, R.CRC_POLY_A, 0x80000001)
    await ls.write(INSTR, 0xe021)  # set x,1
    await ls.write(INSTR, 0xe001)
    await program(ls, 0, 0xa042, 0x4021)  # nop then in x,1
    await ls.write(R.CTRL, 1)
    await ls.write(R.CRC_POLY_A, 7)
    await ls.step()
    assert m.last[0].crc_bit == 1
    assert m.crc_reg == 0x80000001 and m.crc_poly[0] == 7


@cocotb.test()
async def pages(dut):
    ls = await start(dut)
    m = ls.model
    await virtual(ls, 0, 27, True)
    await ls.write(INSTR, 0xe007)
    await ls.write(R.PAGE_LOAD, 3)
    assert m.page_pins[0] == 6 and m.pg_page == 3
    await ls.write(R.PAGE_LOAD, 4)
    await ls.write(R.PAGE_LOAD, 5)
    assert m.pend[0] and m.pend_page[0] == 5
    for _ in range(110):
        if m.pg_word == 32 and not m.sw_stage:
            break
        await ls.step()
    assert m.pg_word == 32 and not m.sw_stage
    await ls.write(INSTR, WAIT_HIGH)  # allowed even while held
    await ls.step()
    assert m.pg_jump and m.last[0].stalled and m.sm[0].exec_instr == 0
    await ls.write(R.PAGE_LOAD, 7)
    assert m.pg_page == 7 and m.hold == 1 and not m.pend[0]


@cocotb.test()
async def fifo_edges(dut):
    ls = await start(dut)
    m = ls.model
    for level in (0, 1, 4):
        await ls.reset()
        for i in range(level):
            await ls.write(TX, i + 1)
        await ls.write(INSTR, PULL)
        await ls.write(TX, 9)
        assert list(m.fifo[0].tx) == ([2, 3, 4] if level == 4 else [9])
        assert m.sm[0].osr == int(level > 0)
        assert m.fdebug == {0: 1 << 24, 1: 0, 4: 1 << 16}[level]
        await ls.reset()
        for _ in range(level):
            await ls.write(INSTR, PUSH)
        await ls.write(INSTR, PUSH)
        await ls.read(RX)
        assert len(m.fifo[0].rx) == (3 if level == 4 else 1)
        assert m.fdebug == {0: 1 << 8, 1: 0, 4: 1}[level]

    await ls.reset()
    await ls.write(SHIFT, JOIN_TX)
    await ls.write(TX, 9)
    assert not m.fifo[0].tx and not m.fdebug
    for op in (PUSH, PULL):
        await ls.reset()
        await program(ls, 0, 0xa042, op)
        await ls.write(TX, 9)
        await ls.write(R.CTRL, 1)
        await ls.write(SHIFT, JOIN_TX)
        await ls.step()
        assert not m.fifo[0].rx and not m.fifo[0].tx and not m.fdebug
        if op == PUSH:
            assert m.last[0].push
        else:
            assert m.sm[0].osr == 9


async def question(ls):
    await ls.write(INSTR, PUSH)
    await ls.step()
    assert list(ls.model.fifo[0].rx) == [0]


@cocotb.test()
async def streams(dut):
    ls = await start(dut)
    m = ls.model
    await ls.write(R.STORE_DATA, 0x1234)
    await ls.step()
    await ls.write(R.STREAM_TX, ONE_WORD)
    await ls.write(R.STREAM_TX, 0)
    assert "macro: tx" in m.did and not m.tx.have
    await ls.step()
    assert not m.fifo[0].tx

    for mode in (LOOK, ONE_WORD):
        await ls.reset()
        await question(ls)
        await ls.write(R.STREAM_RX, mode)
        await ls.write(R.STREAM_RX, 0)
        assert "engine: rx" in m.did and not m.fifo[0].rx and not m.rx.have
        await ls.step()
        assert not m.rx.ans_have and m.mem[0] == 0x1234

    await ls.reset()
    await question(ls)
    await ls.write(R.STREAM_RX, LOOK)
    await ls.step()
    await ls.write(R.STREAM_RX, 0)
    assert "macro: look" in m.did and not m.rx.ans_have
    await ls.step()
    assert not m.fifo[0].tx

    # A stop cannot undo an already granted push or SRAM write.
    await ls.reset()
    await ls.write(R.STREAM_TX, ONE_WORD)
    await ls.step()
    await ls.write(R.STREAM_TX, 0)
    assert list(m.fifo[0].tx) == [0x12341234]
    await question(ls)
    await ls.write(R.STREAM_RX, ONE_WORD)
    await ls.step()
    await ls.write(R.STREAM_RX, 0)
    assert "macro: rx_store" in m.did and not m.rx.run and m.rx.addr == 0
    await ls.write(R.STORE_PTR, 0)
    await ls.step()
    assert await ls.read(R.STORE_DATA) == 0


@cocotb.test()
async def stream_flush(dut):
    ls = await start(dut)
    m = ls.model
    for lookup in (False, True):
        await ls.reset()
        if lookup:
            await question(ls)
            await ls.write(R.STREAM_RX, LOOK)
            await ls.step()
        else:
            await ls.write(R.STREAM_TX, ONE_WORD)
        await ls.write(SHIFT, JOIN_TX)
        assert m.rx.ans_have if lookup else m.tx.have
        await ls.step()
        assert ("engine: look_tx" if lookup else "engine: tx") in m.did
        assert not m.rx.ans_have and not m.tx.have and not m.fdebug
        await ls.step()
        assert not m.fifo[0].tx


@cocotb.test()
async def receiver(dut):
    ls = await start(dut)
    m = ls.model
    on = (1 << 10) | (1 << 5)
    # Four clocks per bit. Find the exact delivery edges with no consumer.
    bits = [1, 0] * 5 + [1, 1, 1, 0]
    wave = [x for bit in bits for x in (1-bit, 1-bit, bit, bit)] + [0] * 12
    arrivals = []
    for action in ("observe", "take", "restart", "disable", "start"):
        await ls.reset()
        await config(ls, EXT, 1 << 14)
        await config(ls, R.CODER_CTRL, on)
        for t, x in enumerate(wave):
            bus = None
            if action in ("take", "restart") and t == arrivals[1] - 1:
                bus = ("w", INSTR, 0x4001)
            if action == "restart" and t == arrivals[1]:
                bus = ("w", R.CTRL, 0x10)
            if action == "disable" and t == arrivals[1] - 2:
                bus = ("w", R.CODER_CTRL, 0)
            await ls.step(x, bus)
            if action == "observe" and "bit" in m.mrx_did:
                arrivals.append(t)
            if action != "observe" and t == arrivals[1]:
                if action == "take":
                    assert m.last[0].mrx_take and m.sm[0].isr == 1 << 31
                    assert m.mrx_valid and m.mrx_bit == 0
                if action == "restart":
                    assert m.last[0].mrx_take and m.sm[0].isr_cnt == m.sm[0].isr == 0
                    assert m.mrx_valid and m.mrx_bit == 0
                if action == "disable":
                    assert "bit" in m.mrx_did and not m.mrx_valid
        if action == "observe":
            assert len(arrivals) == 2 and m.mrx_valid and not m.mrx_bit
        if action == "start":
            assert m.mrx_valid
            for x in wave:
                await ls.step(x)
                if "start" in m.mrx_did:
                    break
            assert "start" in m.mrx_did and not m.mrx_valid


@cocotb.test()
async def page_sequencer(dut):
    ls = await start(dut)
    m = ls.model
    await ls.write(R.STORE_DATA, 0xe022)
    await ls.step()
    await ls.write(R.PAGE_LOAD, 0)
    await ls.step()
    assert m.pg_have
    await ls.write(R.IMEM_DATA, 0xe021)  # host wins the bus, all machines
    assert m.pg_have and m.imem_ptr == 1
    await ls.step()
    await ls.step()
    assert m.pg_have and not m.sw_stage
    await ls.step()
    assert m.pg_word == 1 and m.sw_stage == 1
    await ls.write(R.CODER_CTRL, 1)  # setup
    await ls.write(R.IMEM_DATA, 0xe023)  # go
    assert m.imem_ptr == 1 and m.sw_stage == 0
    assert await ls.read(R.CODER_CTRL) == 0
    for i, word in enumerate((0xe022, 0xe021)):
        assert await ls.read(R.sm_reg(i, R.SM_INSTR)) == word


@cocotb.test()
async def store_port(dut):
    ls = await start(dut)
    m = ls.model
    await question(ls)
    await ls.write(R.STREAM_RX, ONE_WORD)
    await ls.step()
    assert m.rx.have
    await ls.write(R.STORE_DATA, 0x5678)
    assert m.rx.have and m.mem[0] == 0x5678
    await ls.write(R.STORE_PTR, 0)
    assert m.rx.have and m.refill
    await ls.step()
    assert m.rx.have and m.ahead == 0x5678
    await ls.step()
    assert not m.rx.have
    await ls.write(R.STORE_PTR, 0)
    await ls.step()
    assert await ls.read(R.STORE_DATA) == 0  # delayed RX overwrote host


@cocotb.test()
async def store_link(dut):
    ls = await start(dut)
    m = ls.model
    for incoming in (True, False):
        await ls.reset()
        await config(ls, R.sm_reg(1, R.SM_EXTCTRL), 1 << 11)
        if incoming:
            await ls.write(INSTR, PUSH)
            await ls.write(R.STREAM_RX, ONE_WORD)
        else:
            await ls.write(R.STREAM_TX, ONE_WORD | (1 << 28))
            await ls.write(INSTR, PUSH)
            await ls.write(R.IRQ, 0)  # defer engine while PUSH runs
        assert m.fifo[0].rx and not m.fifo[1].tx
        await ls.step()
        assert not m.linked
        if incoming:
            assert m.rx.have and not m.fifo[0].rx
        else:
            assert m.fifo[0].rx and len(m.fifo[1].tx) == 1
            await ls.step()
            assert 1 in m.linked and len(m.fifo[1].tx) == 2


@cocotb.test()
async def config_sampling(dut):
    """Two edges on which a write of the host's changes a setting in the very
    clock the store uses it. The Verilog works with the setting it had at the
    start of the clock. The model's store used the new one until this test
    showed it (found by the second tool's audit); it now takes the old one
    too, and the comparison at every step says so."""
    ls = await start(dut)
    m = ls.model

    # where SET goes changes in the clock a program asks for a page with SET
    await virtual(ls, 0, 27)
    await program(ls, 0, 0xa042, 0xe005)
    await ls.write(R.CTRL, 1)
    await ls.write(R.sm_reg(0, R.SM_PINCTRL), R.PINCTRL_RESET)
    await ls.step()
    assert int(dut.v_st_hold.value) == 1 and int(dut.v_st_page_pins.value) == 5
    assert m.hold == 1 and m.page_pins[0] == 5

    # which half of a pushed word the store takes changes in the clock it takes one
    await ls.reset()
    await ls.write(INSTR, 0xe025)  # set x,5
    await ls.write(INSTR, 0xa0c1)  # mov isr,x
    await ls.write(INSTR, PUSH)
    await ls.write(R.STREAM_RX, ONE_WORD)
    await ls.write(EXT, 1 << R.EXTCTRL_HOSTRX_TOP_LSB)
    assert list(m.fifo[0].rx) == [5]
    await ls.step()
    assert (int(dut.v_st_rx.value) & 0x1ffff) == 0x10005
    assert m.rx.have and m.rx.word == 5


@cocotb.test()
async def divider_and_refill(dut):
    ls = await start(dut)
    m = ls.model
    await config(ls, R.sm_reg(0, R.SM_CLKDIV), 9 << 16)
    await config(ls, R.INPUT_SYNC_BYPASS, 1)
    await config(ls, EXT, 1 << 13)
    await ls.step(1)
    assert m.edge_synced == [0] and m.sm[0].div_cnt == 4
    await ls.write(R.CTRL, 1 << 8)
    assert m.edge_synced == [0] and m.sm[0].div_cnt == 0

    for op in (0xa0e1, 0x6060, PULL):  # mov osr,x / out null,32 / pull
        await ls.reset()
        await config(ls, SHIFT, 1 << 17)
        await ls.write(TX, 17)
        await ls.write(TX, 18)
        await ls.write(INSTR, op)
        await ls.step()
        if op == 0xa0e1:
            assert m.sm[0].osr == 0 and list(m.fifo[0].tx) == [17, 18]
        else:
            assert m.sm[0].osr == 17 and list(m.fifo[0].tx) == [18]
            assert m.last[0].stalled == (op == 0x6060)
            await ls.write(R.CTRL, 1)  # retry OUT, consuming 17 and refilling
            if op == 0x6060:
                assert m.sm[0].osr == 18 and not m.fifo[0].tx


@cocotb.test()
async def tx_halves(dut):
    ls = await start(dut)
    m = ls.model
    for op, expected in ((0xe003, 3), (0xe083, 1), (0x6001, 1), (0xb042, 3)):
        # SET pins, SET dirs, fresh coded OUT, or NOP with side 1.
        await ls.reset()
        await config(ls, EXT, 1 << 14)
        await config(ls, R.CODER_CTRL, 1 << 10)
        pins = (2 << 20) | (2 << 26)
        if op == 0xb042:
            pins |= 1 << 29
        await config(ls, R.sm_reg(0, R.SM_PINCTRL), pins)
        await program(ls, 0, 0x7001 if op == 0xb042 else 0x6001, op)
        await ls.write(INSTR, 0xe083)
        await ls.write(R.CTRL, 1)
        await ls.step()
        assert m.pad_out == 1 and m.sm[0].cod_tx_flip
        await ls.step()
        assert m.pad_out == expected and m.sm[0].cod_tx_flip == (op == 0x6001)
    await ls.reset()
    await config(ls, EXT, 1 << 14)
    await config(ls, R.CODER_CTRL, 1 << 10)
    await config(ls, R.sm_reg(0, R.SM_PINCTRL), 2 << 20)
    await ls.write(INSTR, 0x6001)
    await ls.step()
    assert m.pad_out == 1 and not m.sm[0].cod_tx_flip  # OE off cancels rearm


@cocotb.test()
async def blocked_streams(dut):
    ls = await start(dut)
    m = ls.model
    for lookup in (False, True):
        await ls.reset()
        for i in range(4):
            await ls.write(TX, i)
        if lookup:
            await question(ls)
            await ls.write(R.STREAM_RX, LOOK)
            await ls.step()
        else:
            await ls.write(R.STREAM_TX, ONE_WORD)
        await ls.step()
        assert m.rx.ans_have if lookup else m.tx.have
        await ls.write(R.STREAM_RX if lookup else R.STREAM_TX, 0)
        assert not m.tx.have and not m.rx.ans_have
        await ls.write(INSTR, PULL)
        await ls.step()
        await ls.step()
        assert list(m.fifo[0].tx) == [1, 2, 3]

    await ls.reset()
    await question(ls)
    await ls.write(R.STREAM_RX, ONE_WORD)
    await ls.write(R.STORE_DATA, 0xabcd)  # pop RX, force read-ahead next
    assert m.rx.have
    await ls.write(R.STREAM_RX, 0)
    assert "macro: read ahead" in m.did and not m.rx.have
    await ls.write(R.STORE_PTR, 0)
    await ls.step()
    assert await ls.read(R.STORE_DATA) == 0xabcd


@cocotb.test()
async def crc_controls(dut):
    ls = await start(dut)
    m = ls.model
    await virtual(ls, 0, 24, True)
    await config(ls, R.CRC_POLY_A, 0x80000001)
    await ls.write(INSTR, 0xe021)  # set x,1 side 0
    await ls.write(INSTR, 0xf001)  # set pins,1 side 1
    await ls.write(INSTR, 0x4021)  # in x,1 side 0
    await ls.step()
    assert not m.crc_en and m.crc_reg == 0x80000001

    await ls.reset()
    await virtual(ls, 0, 24)
    await config(ls, R.CRC_POLY_A, 0x80000001)
    await config(ls, R.CRC_CTRL, 1)
    await config(ls, SHIFT, 1 << 17)
    await ls.write(INSTR, 0xe003)  # enable and send
    await ls.write(INSTR, 0x4021)  # data step ignored in send mode
    await ls.write(TX, 0x1234)
    assert m.crc_reg == 0xffffffff
    await ls.write(INSTR, 0x6021)  # out x,1 gets CRC, autopull still runs
    await ls.step()
    assert m.sm[0].x == 1 and m.crc_reg == 0xfffffffe
    assert not m.fifo[0].tx and m.sm[0].osr == 0x1234


@cocotb.test()
async def engine_order(dut):
    ls = await start(dut)
    m = ls.model
    await ls.write(R.STORE_DATA, 11)
    await ls.write(R.STORE_DATA, 22)
    await ls.step()
    await question(ls)
    await ls.write(R.STREAM_RX, LOOK)
    await ls.write(R.STREAM_TX, 0x80020001)
    await ls.step()
    assert m.rx.ans_have and not m.tx.have  # lookup before TX fetch
    await ls.write(R.IRQ, 0)  # keep answer waiting through TX fetch
    assert m.rx.ans_have and m.tx.have
    await ls.step()
    assert m.rx.ans_have and list(m.fifo[0].tx) == [0x00160016]
    await ls.step()
    assert list(m.fifo[0].tx) == [0x00160016, 0x000b000b]
