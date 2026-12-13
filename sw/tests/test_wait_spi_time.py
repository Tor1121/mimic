"""How long a write over SPI takes in the model when it has to wait inside
the chip for a page word.

On the chip a write that waits does not stretch its transaction: the wait
is a clock or two inside the pause that follows every transaction
(`test/wait_bursts.py` measures the strobes). The model works one
transaction at a time and says of itself that it gives roughly the number
of clocks: it adds the one or two clocks of the wait to the time. This
test holds it to that: never shorter than the chip, never more than two
clocks longer. (Found by the second AI tool in its review of the wait,
pull request 50.)
"""
from mimic import regs as R
from mimic.sim import Sim


def duration(offset, store=True, filter_off=True):
    sim = Sim(spi=True, store=store, write_clk_per_bit=4)
    if filter_off:
        sim.model_bus.write(R.SYSCFG, 1 << R.SYSCFG_HOSTFILT_OFF_LSB)
    sim.model_bus.write(R.IMEM_PTR, 0x800)
    if store:
        sim.model_bus.write(R.PAGE_LOAD, 0)
    sim.run(offset)
    before = sim.model.cycle
    sim.bus.write(R.IMEM_DATA, 0xface)
    assert sim.model.imem[3][0] == 0xface and sim.model.imem_ptr == 1
    return sim.model.cycle - before


def test_a_write_that_waits_costs_the_model_two_clocks_at_most():
    for filter_off, per_bit in ((True, 4), (False, 6)):
        # the command, two bytes of data, and the model's two bit periods between transactions
        expected = (8 + 16 + 2) * per_bit
        assert duration(0, store=False, filter_off=filter_off) == expected
        clocks = [duration(i, filter_off=filter_off) for i in range(3)]
        assert all(expected <= c <= expected + 2 for c in clocks), clocks
        if filter_off:      # (at a sixth of the clock the one swap is over before the word is in)
            assert max(clocks) > expected, "no write waited: the test did not test"
