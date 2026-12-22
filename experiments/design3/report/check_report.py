"""Observe both wires. The report exists only outside the armed bridge."""
import pytest

from bench import FAULTS, run_chip

REPORT = bytes.fromhex("7fc3ff018000a601")


def test_assisted():
    _, line, service = run_chip(REPORT, assisted=True, spi=True)
    assert line.check(REPORT)
    assert service.reads == 4 and service.writes == 148
    assert line.usb_end < line.ether_start


@pytest.mark.parametrize("index", range(64))
def test_changed_after_setup(index):
    # Every bit changes the packet, whether or not it shifts a stuff bit.
    report = (int.from_bytes(REPORT, "little") ^ (1 << index)).to_bytes(8, "little")
    _, line, service = run_chip(report)
    assert line.check(report)
    assert service.reads == service.writes == 0
    assert line.ether_start < line.usb_end


@pytest.mark.parametrize("pid", ["DATA0", "DATA1"])
@pytest.mark.parametrize("report", [REPORT, bytes(8), bytes([255] * 8), bytes([0xAA] * 8)])
def test_data_and_stuff(pid, report):
    _, line, service = run_chip(report, pid=pid)
    assert line.check(report)
    assert service.reads == service.writes == 0


@pytest.mark.parametrize("fault", FAULTS)
def test_no_ack_no_frame(fault):
    _, line, service = run_chip(REPORT, fault=fault)
    assert line.check(None)
    assert service.reads == service.writes == 0


def test_assisted_reject():
    _, line, service = run_chip(REPORT, fault="crc", assisted=True)
    assert line.check(None)
    assert service.reads == 1 and service.writes == 0


@pytest.mark.parametrize("address,endpoint", [(1, 1), (63, 4), (111, 12), (127, 15)])
def test_configured_token(address, endpoint):
    _, line, service = run_chip(REPORT, address=address, endpoint=endpoint)
    assert line.check(REPORT)
    assert service.reads == service.writes == 0
