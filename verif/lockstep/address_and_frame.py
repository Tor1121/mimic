"""Check both address results while Ethernet uses both edges of the clock."""
import cocotb

from mimic import regs as R
from mimic.model import MRX_DATA
from mimic.peers_eth import Cable
from test_lockstep import start, u


@cocotb.test()
async def compare_during_frame(dut):
    ls = await start(dut)
    coder = ((1 << R.CODER_PAIR_EN_LSB) | (1 << R.CODER_MANCH_LSB) |
             (6 << R.CODER_PAIR_LSB))
    await ls.write(R.MRX_CLOCK, 2)
    await ls.write(R.CODER_CTRL, coder)
    await ls.step()
    await ls.step()
    for address, reg in enumerate((R.PIN_MATCH, R.PIN_MATCH_B), 1):
        await ls.write(reg, (0x8C << 16) | (address << 2))
        await ls.step()
        await ls.step()

    wire = Cable(sample_ns=500 / 48, seed=93)
    wire.send(bytes(range(64)), gap=2000, bit_ns=100 / 1.0001, jitter=12.5)
    observed = set()
    events = []
    for i in range(3400):
        address = (i // 9) % 4
        inactive = (i // 36) % 2
        pins = address << 2 | inactive << 7
        mid = pins | wire.sample() << 6
        await ls.step(pins | wire.sample() << 6, mid=mid, peek=R.PINS)
        got = u(dut.dut.match_q) | u(dut.dut.match_b_q) << 1
        assert got == ls.model.match_q | ls.model.match_b_q << 1
        assert u(dut.dut.u_mrx.phase_hi) == ls.model.mrx_phase_hi
        if i % 9 == 8 and ls.model.mrx[1] == MRX_DATA:
            assert got == (address if not inactive and address in (1, 2) else 0)
            observed.add((address, inactive))
        events += ls.model.mrx_did
    assert events.count("start") == events.count("end") == 1
    assert events.count("bit") == 68 * 8
    assert len(observed) == 8
