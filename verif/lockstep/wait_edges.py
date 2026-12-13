"""A host write that waits for the sequencer, at its edges: every register
behind the sequencer at each of the three clocks of a page word; a second
access or a reset while a write waits; four machines asking for pages at
once; how soon the next write may follow one that waited; switching pages
off in the middle of a swap; and the store taking a word in the clock a
setting changes.

Written by the second AI tool in its review of the wait (pull request 50).
Changed here: the pin comparator's register is in the list, and the last
two tests, which showed the model taking the wrong half of a word, now
demand that model and Verilog agree (the model is corrected).

    make -C verif/lockstep MODULE=wait_edges COCOTB_TEST_MODULES=wait_edges
"""
import cocotb

from mimic import regs as R
from test_lockstep import rtl_snapshot, start, u

CRC = {R.CRC_POLY_A: "poly_a", R.CRC_RES_A: "res_a",
       R.CRC_POLY_B: "poly_b", R.CRC_RES_B: "res_b"}
MASKS = {R.INPUT_SYNC_BYPASS: 0xffff, R.INTE: 0xffff, R.SYSCFG: R.SYSCFG_WMASK,
         R.PAD_OUT_INV: 0xffff, R.PAD_IN_INV: 0xffff, R.PAD_OE_INV: 255,
         R.CRC_CTRL: 0x303, R.CODER_CTRL: 0xfff, R.IMEM_DATA: 0xffff, R.PIN_MATCH: 0xffffffff,
         **dict.fromkeys(CRC, 0xffffffff)}
for sm in range(4):
    for off, mask in [(R.SM_CLKDIV, R.CLKDIV_WMASK), (R.SM_EXECCTRL, R.EXECCTRL_WMASK),
                      (R.SM_SHIFTCTRL, R.SHIFTCTRL_WMASK), (R.SM_PINCTRL, 0xffffffff),
                      (R.SM_EXTCTRL, R.EXTCTRL_WMASK | 1 << R.EXTCTRL_PAGES_LSB)]:
        MASKS[R.sm_reg(sm, off)] = mask


def check_memory(ls, sm, words):
    assert ls.model.imem[sm] == words
    assert u(ls.dut.dut.g_sm[sm].mem) == sum(w << (16*i) for i, w in enumerate(words))


async def begin(ls, phase, stream=False):
    await ls.reset()
    if stream:
        await ls.write(R.STREAM_RX, 0x80010000)
        assert ls.model.rx.run
    await ls.write(R.IMEM_PTR, 0xc1f)  # multicast and wrap
    await ls.write(R.PAGE_LOAD, 0)
    await ls.step()                    # fetch
    for _ in range(phase):
        await ls.step()
    assert ls.model.ew == (0, 2, 1)[phase]


@cocotb.test()
async def each_target_each_phase(dut):
    ls = await start(dut)
    core = dut.dut
    assert len(MASKS) == 34 and all(R.is_sequenced(a) for a in MASKS)
    for addr, mask in MASKS.items():
        for phase, delay in enumerate((0, 2, 1)):
            await begin(ls, phase)
            data = (0x2b57a53f ^ (addr << 16)) & mask
            # Count setup and write pulses separately, including a possible
            # duplicate. Page words go only to SM0, host words to SM2+3.
            for t in range(8):
                await ls.step(bus=("w", addr, data) if not t else None)
                assert bool(ls.model.wait) == (t < delay)
                for stage, sig in enumerate((core.sw_setup, core.sw_go), 1):
                    model = ls.model.sw_stage == stage and (
                        ls.model.sw_addr != R.IMEM_DATA or ls.model.iw_mask != 1)
                    rtl = u(sig) and (u(core.sw_addr) != R.IMEM_DATA or u(core.iw_mask) != 1)
                    assert model == rtl == (t == delay + stage - 1), (addr, phase, t)
                    if rtl:
                        assert u(core.sw_addr) == ls.model.sw_addr == addr
                        assert u(core.sw_data) == ls.model.sw_data == data
            if addr == R.IMEM_DATA:
                assert await ls.read(R.IMEM_PTR) == 0xc00
                check_memory(ls, 1, [0]*32)
                for i in (2, 3):
                    check_memory(ls, i, [0]*31 + [data])
            elif addr in CRC:
                pair = ls.model.crc_poly if "poly" in CRC[addr] else ls.model.crc_res
                assert u(getattr(core.u_crc, CRC[addr])) == pair[int(CRC[addr].endswith("b"))] == data
            else:
                got = await ls.read(addr)
                if addr >= R.SM_BASE and addr % 16 == R.SM_EXTCTRL:
                    got |= ls.model.pages_en[(addr - R.SM_BASE)//16] << R.EXTCTRL_PAGES_LSB
                assert got == data, (addr, phase, got, data)


@cocotb.test()
async def replace_or_reset(dut):
    ls = await start(dut)
    for phase, gap in [(1, 1), (1, 2), (2, 1)]:
        for second in [("r", R.ID), ("r", R.PAGE_LOAD), ("w", R.INTE, 7),
                       ("w", R.STREAM_RX, 0), ("w", R.CTRL, 0), None]:
            await begin(ls, phase, stream=True)
            await ls.write(R.IMEM_DATA, 0xface)
            for _ in range(gap - 1):
                await ls.step()
            assert ls.model.wait
            if second is None:
                await ls.reset()
            else:
                await ls.step(bus=second)
            for _ in range(8):
                await ls.step()
            assert not ls.model.wait
            assert ls.model.rx.run == (second not in (None, ("w", R.STREAM_RX, 0)))
            assert await ls.read(R.IMEM_PTR) == (0xf00 if second is None else 0xc1f)
            assert await ls.read(R.INTE) == (7 if second == ("w", R.INTE, 7) else 0)
            for i in (2, 3):
                check_memory(ls, i, [0]*32)
            if second is None:
                assert await ls.read(R.PAGE_LOAD) == 0


@cocotb.test()
async def queued_pages(dut):
    ls = await start(dut)
    for i in range(128):
        await ls.write(R.STORE_DATA, 0x5000 + i)
        await ls.step()
    # Start all four on SET PINS, i in the same clock, then leave them
    # disabled so the replacement programs cannot request another page.
    for i in range(4):
        await ls.write(R.IMEM_PTR, 1 << (8+i))
        for addr, value in [(R.IMEM_DATA, 0xe000 + i),
                            (R.sm_reg(i, R.SM_PINCTRL), (5 << 26) | (27 << 5)),
                            (R.sm_reg(i, R.SM_EXTCTRL), 1 << R.EXTCTRL_PAGES_LSB)]:
            await ls.write(addr, value)
            await ls.step()
            await ls.step()
    await ls.write(R.CTRL, 15)
    await ls.write(R.CTRL, 0)
    assert ls.model.did.count("page asked by a program") == 4
    assert ls.model.hold == 15
    order = []
    for t in range(520):
        active = ls.model.pg_sm
        await ls.step(bus=("w", R.INTE, t+1) if t % 16 == 0 else None)
        if t % 16 == 5:
            assert ls.model.inte == u(dut.dut.inte) == t-4
        if "swap done" in ls.model.did:
            order.append(active)
    assert order == [0, 1, 2, 3] and not ls.model.hold
    for i in range(4):
        check_memory(ls, i, list(range(0x5000 + 32*i, 0x5020 + 32*i)))


@cocotb.test()
async def spacing_after_replay(dut):
    """Spacing on the raw bus counts from acceptance, even after wait clears."""
    ls = await start(dut)
    # With the store idle three clocks are sufficient.
    await ls.write(R.INTE, 1)
    await ls.step()
    await ls.step()
    await ls.write(R.IMEM_DATA, 0xface)
    await ls.step()
    assert await ls.read(R.IMEM_PTR) == 0xf01
    check_memory(ls, 3, [0xface] + [0]*31)
    for phase in (0, 1, 2):
        for gap in (3, 4, 5):
            await begin(ls, phase)
            await ls.write(R.INTE, 1)
            for _ in range(gap - 1):
                await ls.step()
            assert ls.model.wait is None
            await ls.write(R.IMEM_DATA, 0xface)
            for _ in range(5):
                await ls.step()
            assert await ls.read(R.INTE) == 1
            taken = gap >= (3, 5, 4)[phase]
            assert await ls.read(R.IMEM_PTR) == (0xc00 if taken else 0xc1f)
            check_memory(ls, 3, [0]*31 + [0xface if taken else 0])


@cocotb.test()
async def disable_pages(dut):
    """PAGES gates program requests. Clearing it should finish the active swap."""
    ls = await start(dut)
    ext = R.sm_reg(0, R.SM_EXTCTRL)
    await ls.write(ext, 1 << R.EXTCTRL_PAGES_LSB)
    await ls.step()
    await ls.step()
    assert ls.model.pages_en[0]
    await ls.write(R.PAGE_LOAD, 0)
    await ls.step()
    await ls.step()
    await ls.write(ext, 0)
    assert ls.model.wait
    for _ in range(110):
        await ls.step()
    assert not ls.model.pages_en[0] and ls.model.swaps == 1 and not ls.model.hold
    check_memory(ls, 0, ls.model.mem[:32])


async def rx_collision(dut, paging):
    """The store takes a machine's word in the clock in which a write of
    EXTCTRL changes which half it takes: the half that was set before. The
    model took the new half until the second tool's review showed it."""
    ls = await start(dut)
    instr = R.sm_reg(1, R.SM_INSTR)
    await ls.write(instr, 0xe021)  # set x, 1
    await ls.write(instr, 0xa0c1)  # mov isr, x
    await ls.step(bus=("w", R.PAGE_LOAD, 0) if paging else None)
    await ls.write(instr, 0x8020)  # push
    await ls.write(R.STREAM_RX, 0x90810080)
    await ls.write(R.sm_reg(1, R.SM_EXTCTRL), 1 << R.EXTCTRL_HOSTRX_TOP_LSB)
    assert bool(ls.model.wait) == paging
    for _ in range(4):
        await ls.step()
    assert ls.model.mem[128] == 1          # the low half, as set when the word was taken


@cocotb.test()
async def rx_on_extctrl_commit(dut):
    await rx_collision(dut, True)


@cocotb.test()
async def rx_without_swap(dut):
    await rx_collision(dut, False)
