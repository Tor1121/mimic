"""Two FlexRay frames that have identical rising-edge pad samples.

Use the repository's unmodified receiver in verif/heldout/runs2/flexray.
At 40 MHz a 10 Mbit/s bit spans eight half periods, at 48 MHz it spans 9.6.
"""
import pytest

import driver
from mimic import regs as R
from mimic.model import MRX_DATA
from mimic.sim import Sim

PAD = 12
VOTE = 0x6D                    # unused on main
FRAMES = [driver.header(41, 1, 7) + [0xA5, last] for last in (0, 1)]
LINES = [[1] * 64 + driver.line_bits(data) + [1] * 64 for data in FRAMES]


def samples(which, mhz, noisy=True, phase=0):
    # A falling edge immediately precedes each rising edge. When the two
    # bits disagree, alternate the rising samples and leave the falling
    # samples correct. At most two of any five samples in a bit are wrong.
    for tick in range((len(LINES[0]) * mhz - phase) // 10):
        mid = (10 * tick + phase) // mhz
        now = (10 * tick + 5 + phase) // mhz
        low = LINES[which][mid]
        common = noisy and LINES[0][now] != LINES[1][now]
        high = (tick & 1) if common else LINES[which][now]
        yield low << PAD, high << PAD


def receive(which, mhz, noisy, vote, phase, flip=None):
    b = Sim()
    b.pads_in = 1 << PAD
    b.host.coder_config(nrzi=False, stuff=0, pair=PAD)
    if vote:
        b.bus.write(VOTE, 1)
    rx = driver.FlexRayRx(b.host, 1, PAD, clk_hz=mhz * 1_000_000)
    for tick, (falling, rising) in enumerate(samples(which, mhz, noisy, phase)):
        if flip == 2 * tick:
            falling ^= 1 << PAD
        if flip == 2 * tick + 1:
            rising ^= 1 << PAD
        b.model.step(rising, mid=falling)
    return [(f["data"], f["crc_ok"], f["crc_ok_host"]) for f in rx.read()]


@pytest.mark.parametrize("mhz", [40, 48])
@pytest.mark.parametrize("phase", [0, 5])
def test_two_distinct_frames(mhz, phase):
    wanted = [[(data, True, True)] for data in FRAMES]
    assert [receive(i, mhz, False, False, phase) for i in (0, 1)] == wanted
    traces = [list(samples(i, mhz, phase=phase)) for i in (0, 1)]
    assert traces[0] != traces[1]
    assert [p for _, p in traces[0]] == [p for _, p in traces[1]]
    raw = [receive(i, mhz, True, False, phase) for i in (0, 1)]
    assert raw[0] == raw[1] and raw != wanted
    got = [receive(i, mhz, True, True, phase) for i in (0, 1)]
    print(mhz, "MHz, raw", raw, "requested vote", got)
    assert got == wanted


@pytest.mark.parametrize("mhz", [40, 48])
@pytest.mark.parametrize("mode", [0, 1, 2])
@pytest.mark.parametrize("invert", [False, True])
@pytest.mark.parametrize("phase", [0, 5])
def test_existing_half_cycle_decoder(mhz, mode, invert, phase):
    # The only consumer of the falling-edge sample on main is the Manchester
    # receiver. A program can see frame and consume decoded bits, not its state.
    for which in (0, 1):
        b = Sim()
        b.pads_in = 1 << PAD
        b.bus.write(R.PAD_IN_INV, int(invert) << PAD)
        b.bus.write(R.MRX_CLOCK, mode)
        b.host.coder_config(nrzi=False, stuff=0, pair=PAD, manchester=True)
        assert b.model.cod_pair == PAD and b.model.cod_manch and b.model.mrx_clock == mode
        assert b.model.in_inv == int(invert) << PAD
        for falling, rising in samples(which, mhz, phase=phase):
            b.model.step(rising, mid=falling)
            assert b.model.mrx[1] != MRX_DATA and not b.model.mrx_valid
