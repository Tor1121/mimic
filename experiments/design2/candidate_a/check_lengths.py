"""Test a damaged frame and recovery at every legal untagged Ethernet length."""
import os
from pathlib import Path

import pytest

from mimic import regs as R
from mimic.sim import Sim
from mimic.drivers.ethernet import StoreEthernet
from test_ethernet_store_rx import RX, TX, TD, RD
from lengths import Wire, bad_frame, encode, expected, frame, select, verified

# Requiring the choice prevents accidentally comparing a build against itself.
MODE = os.environ["RECEIVE_BUILD"]
assert MODE in ("main40", "off40", "fixed48", "follow48")
assert hasattr(R, "MRX_CLOCK") == (MODE != "main40")


def receiver(spi=False):
    line = Wire(RD)
    b = Sim(pads=line.sample, mid=line.sample, spi=spi)
    if MODE != "main40":
        assert b.bus.read(R.MRX_CLOCK) == 0
    select(b, line, MODE)
    link = StoreEthernet(b.host, TX, RX, TD, RD, pulse_log2=None)
    b.host.store_write(761, [0xDEAD])
    return b, line, link


def receive(port, sent, *, cut=None):
    b, line, link = port
    link.listen()
    assert link.poll_raw() is None
    # Only the wire changes while the packet arrives.
    b.run(line.send(sent, cut=cut))
    got = link.poll_raw()
    assert got is not None
    assert got == expected(sent, cut)
    assert b.host.rx_empty(0)
    assert not b.host.stream_left(rx=True)[1]
    assert not b.bus.read(R.FDEBUG) & (1 << R.FDEBUG_RXSTALL_LSB)
    assert link.poll_raw() is None
    assert b.host.store_read(761, 1) == [0xDEAD]
    return encode(*got)


@pytest.mark.parametrize("size", range(64, 1519))
def test_each_length(size):
    packet = frame(size)
    bad = bad_frame(packet)
    assert verified(packet) and not verified(bad)
    assert 1 == sum((x ^ y).bit_count() for x, y in zip(packet, bad))
    port = receiver()
    damaged = receive(port, bad)
    good = receive(port, packet)
    if dest := os.getenv("RECEIVE_OUTPUT"):
        with Path(dest).open("ab") as log:
            log.write(damaged + good)


@pytest.mark.parametrize("fault", ["short", "partial", "over", "fcs"])
def test_spi_recovery(fault):
    port = receiver(spi=True)
    raw, cut = frame(1518), None
    if fault == "short":
        raw = frame(63)
    elif fault == "partial":
        cut = 137*8 + 3
    elif fault == "over":
        raw = frame(1519)
    else:
        raw = raw[:-1] + bytes([raw[-1] ^ 0x40])
    assert not expected(raw, cut)[1]
    receive(port, raw, cut=cut)
    receive(port, frame(65))
