# SPDX-License-Identifier: Apache-2.0
"""Protocol checks with a fresh machine set per test, usable with -p recorder."""
import pytest
from mimic import regs as R
from mimic.sim import Sim

from scanline import arm, check_trace, expected


def run(variant, mode, alpha=5, sdk=False):
    sim = Sim()
    arm(sim.host, variant, mode, alpha, sdk)
    first = len(sim.out)
    sim.run(84)
    got = check_trace(sim.out[first:], sim.oe[first:], mode, alpha, sdk)
    assert sim.out[first + 4] == 0x200
    assert sim.bus.read(R.FLEVEL) == 0
    # Only the timing stream should stall after it runs out of work.
    assert sim.bus.read(R.FDEBUG) == 1 << 27
    assert sim.bus.read(R.IRQ) == 0
    assert tuple(sim.bus.read(R.sm_reg(i, R.SM_ADDR)) for i in range(4)) == (1, 1, 1, 1)
    return got


@pytest.mark.parametrize("variant", (0, 1))
def test_control(variant):
    assert run(variant, "control") != expected("both")


@pytest.mark.parametrize("mode", ("inline", "sticky"))
@pytest.mark.parametrize("variant", (0, 1))
def test_half_solution(mode, variant):
    assert run(variant, mode) != expected("both")


@pytest.mark.parametrize("alpha", range(16))
@pytest.mark.parametrize("variant", (0, 1))
def test_full(variant, alpha):
    # 8..15 are in the OUT data but outside the bus on the package.
    assert run(variant, "both", alpha) != expected("control", alpha)


@pytest.mark.parametrize("mode", ("control", "sticky", "inline", "both"))
def test_sdk_driver(mode):
    # Independent byte expectation for the driver-loaded default image.
    correct = bytes.fromhex("a2 a2 03 70 70 70 a5 a5 71 71 0b 0c 0d")
    assert (run(0, mode, sdk=True) == correct) == (mode == "both")


def test_same_package_traffic():
    from scan_pins import transfers

    for variant, sdk in ((0, False), (1, False), (0, True)):
        control = transfers(variant, "control", sdk=sdk)
        options = transfers(variant, "both", sdk=sdk)
        assert len(control) == 61 and len(options) == 62
        assert options[0] == bytes.fromhex("ea 01 00 00 00")
        assert options[1:] == control
