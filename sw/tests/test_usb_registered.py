"""Smoke tests on the Python model. The RTL sweep crosses all 16 masks."""
import pytest
from mimic.sim import Sim
from usb_split import CASES, exercise


def connect(cable):
    sim = Sim(pads=lambda: cable.sample(sim.model.pads_oe, sim.model.pads_out))
    return sim.host


@pytest.mark.parametrize("case", CASES)
def test_registered_input(case):
    exercise(connect, case, True, 12, 500, True)


def test_low_speed_registered_input():
    exercise(connect, "enumerate", False, 12, -2500, True)


@pytest.mark.parametrize("full", [False, True])
def test_default_still_exposes_the_split(full):
    with pytest.raises(AssertionError, match="out-ack"):
        exercise(connect, "out", full, 12, 0, False)
