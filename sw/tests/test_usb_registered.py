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


@pytest.mark.parametrize("full", [False, True])
def test_original_request(full):
    from usb_split import descriptor_probe
    assert descriptor_probe(connect, full, 12, 0, False) == "missed-twice"
    assert descriptor_probe(connect, full, 12, 0, True) == "P"


@pytest.mark.parametrize("full,ppm", [(True, -500), (False, 2500)])
def test_stuff_bit_after_low_split(full, ppm):
    exercise(connect, "out", full, 2, ppm, True)


def test_stuffed_address():
    from usb_split import descriptor_probe
    assert descriptor_probe(connect, False, 3, 0, True, addr=126) == "P"


def test_registered_resources():
    from mimic import regs
    from mimic.drivers.usb_device import UsbDevice
    from usb_split import PROGRAMS

    host = Sim(pads=lambda: 16).host
    host.bus.idle(8)
    with pytest.raises(ValueError, match="ground"):
        UsbDevice(host, PROGRAMS, 2, registered_input=True)
    with pytest.raises(ValueError, match="ground"):
        UsbDevice(host, PROGRAMS, 6, registered_input=True)
    host = Sim().host
    host.bus.write(regs.INPUT_SYNC_BYPASS, 8)
    with pytest.raises(ValueError, match="synchronized"):
        UsbDevice(host, PROGRAMS, 2, registered_input=True)
    host.clear()
    host.bus.write(regs.PAD_IN_INV, 1)
    before = {name: p.to_source() for name, p in PROGRAMS.items()}
    UsbDevice(host, PROGRAMS, 4, registered_input=True)
    assert host.bus.read(regs.PAD_IN_INV) == 65
    assert host.bus.read(regs.PIN_MATCH) == 0x00100010
    assert before == {name: p.to_source() for name, p in PROGRAMS.items()}
