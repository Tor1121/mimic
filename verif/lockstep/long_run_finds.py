"""What long random runs found: two places where the model and the Verilog
differed, each cut down to a few clocks. The model was wrong both times
and is corrected; these tests keep it so.

The runs were made by the second AI tool (70 seeds of 20,000 clocks on
seeds nobody had run; its report is pull request 53), and it cut the two
failing seeds down to the sequences below.

    make -C verif/lockstep MODULE=long_run_finds COCOTB_TEST_MODULES=long_run_finds
"""
import cocotb

from mimic import regs as R
from test_lockstep import start, u


@cocotb.test()
async def page_asked_in_the_clock_side_set_moves(dut):
    """Seed 1001. A write of PINCTRL puts a machine's side-set on pin 27,
    the pins that ask for a page. In the clock the write takes effect the
    machine's instruction is still mapped the old way: it asks for nothing.
    (The model's store looked at the new setting and started a swap.)"""
    for sm in range(4):
        ls = await start(dut)
        await ls.step(0, ("w", R.sm_reg(sm, R.SM_EXTCTRL), 1 << R.EXTCTRL_PAGES_LSB))
        await ls.step(0, None)
        await ls.step(0, ("w", R.CTRL, 1 << sm))
        await ls.step(0, ("w", R.sm_reg(sm, R.SM_PINCTRL), 0x20006c00))    # one side-set bit, at pin 27
        await ls.step(0, None)
        assert ls.model.hold == 0 and not ls.model.pg_busy and u(dut.v_st_hold) == 0
        for _ in range(4):                  # from the next clock on the instruction (JMP 0, side 0) does ask
            await ls.step(0, None)
        assert ls.model.hold == 1 << sm and u(dut.v_st_hold) == 1 << sm


@cocotb.test()
async def no_second_half_after_manchester_is_switched_off(dut):
    """Seed 1011. A coded OUT in Manchester mode leaves a second half due
    at the next tick. If Manchester is switched off before that tick and
    another coded OUT runs, nothing is due any more. (The model left it
    due.)"""
    ls = await start(dut)
    instr, ext = R.sm_reg(1, R.SM_INSTR), R.sm_reg(1, R.SM_EXTCTRL)
    ops = [
        (ext, 0x4000),              # machine 1 uses the coder
        (instr, 0xe081),            # set pindirs, 1
        None,
        (R.CODER_CTRL, 0x400),      # Manchester on
        None,
        (instr, 0x6001),            # out pins, 1: first half sent, second half due
        (R.CODER_CTRL, 0),          # Manchester off
        (instr, 0x6001),            # out pins, 1
        None,
    ]
    due = []
    for op in ops:
        await ls.step(0, ("w", *op) if op else None)
        due.append(ls.model.sm[1].cod_tx_flip)
    assert 1 in due, "the first OUT left nothing due: the test did not test"
    assert due[-1] == 0 and u(dut.dut.g_sm[1].u_sm.cod_tx_flip) == 0
