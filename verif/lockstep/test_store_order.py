"""Run make lockstep MODULE=test_store_order COCOTB_TEST_MODULES=test_store_order."""
import cocotb

from mimic import regs as R
from mimic.asm import assemble_one
from test_lockstep import start


@cocotb.test()
async def successive_pushes(dut):
    """PUSH clears ISR, so the next PUSH asks for word zero."""
    ls = await start(dut)
    program = assemble_one("""
    .program pair
        pull block
        mov isr, osr
        push block
        push block
        pull block
    done:
        jmp done
    """)
    mode = 0xc4000000
    failures = []
    for case in ("idle", "host", "rearm", "page"):
        await ls.reset()

        async def write(reg, data):
            await ls.step(bus=("w", reg, data))
            for _ in range(2):
                await ls.step()

        await write(R.STORE_PTR, 0)
        await write(R.STORE_DATA, 7)
        await write(R.IMEM_PTR, 1 << R.IMEM_PTR_MASK_LSB)
        for instr in program.instructions:
            await write(R.IMEM_DATA, instr)
        await write(R.sm_reg(0, R.SM_TXF), 0x04000013)
        await write(R.STREAM_RX, mode)
        await ls.step(bus=("w", R.CTRL, 1))
        for _ in range(12):
            if ls.model.sm[0].pc == 3:
                break
            await ls.step()
        assert ls.model.sm[0].pc == 3
        assert list(ls.model.fifo[0].rx) == [0x04000013]
        stored = pulled = None
        for t in range(1, 14):
            bus = None
            if case == "host" and t == 2:
                bus = ("w", R.STORE_DATA, 9)
            if case == "rearm" and t == 1:
                bus = ("w", R.STREAM_RX, mode)
            if case == "page" and t == 1:
                bus = ("w", R.PAGE_LOAD, 0x101)
            await ls.step(bus=bus)
            if t == 1:
                assert list(ls.model.fifo[0].rx) == [0]
            if stored is None and ls.model.mem[0] == 19:
                stored = t
            if pulled is None and ls.model.sm[0].pc == 5:
                pulled = t - 1
        result = ls.model.sm[0].osr
        await write(R.STORE_PTR, 0)
        actual = await ls.step(bus=("r", R.STORE_DATA))
        dut._log.info("%s write +%s, question to pull +%s, OSR=%08x memory=%d",
                      case, stored, pulled, result, actual)
        if actual != 19 or result != 0x00130013:
            failures.append(case + " value")
        if case == "idle" and (stored, pulled) != (2, 4):
            failures.append("idle latency")
        if case == "host" and stored != 3:
            failures.append("host latency")
    assert not failures, failures
