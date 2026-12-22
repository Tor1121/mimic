"""A startup for an empty chip. The frame reader itself stays unchanged."""
import pytest

from check_prefetch import ObservedMemory, Wire, drain
from mimic import regs as R
from mimic.drivers.ethernet import StoreEthernet
from mimic.store import WORDS
from test_ethernet_store_rx import RD, RX, TD, TX, packet
from util import Bench


def control(host):
    # A read does not change these registers. Leave the data port alone.
    regs = (R.CTRL, R.FDEBUG, R.FLEVEL, R.IMEM_PTR, R.STREAM_RX, R.STORE_PTR,
            R.sm_reg(0, R.SM_EXECCTRL), R.sm_reg(0, R.SM_SHIFTCTRL),
            R.sm_reg(0, R.SM_ADDR))
    return [host.bus.read(a) for a in regs]


@pytest.mark.parametrize("clock,spi,busy", [
    (40, False, False), (48, False, False), (48, True, False), (48, True, True)
])
@pytest.mark.parametrize("observe", [True, False], ids=["observe", "replay"])
def test_whole_store(clock, spi, busy, observe):
    from clear import clear_at_power_on

    line = Wire(clock)
    b = Bench(spi=spi, pads=line.sample, mid=line.sample)
    if observe:
        # Make accidental dependence on a Python list of zeros visible.
        mem = b.model.mem = ObservedMemory([0xffff] * WORDS)
    if busy:
        b.bus._idle = None       # SPI alone advances time, as on the board
    before = control(b.host)
    clear_at_power_on(b.host)
    if observe:
        assert mem.writes == [(i, 0) for i in range(WORDS)]
        assert mem.reads == [0] and not mem.early
    assert control(b.host) == before
    # Include the wrap from 1023 to zero, not just the packet buffer.
    assert b.host.store_read(WORDS - 1, 2) == [0, 0]
    if not spi:
        assert b.host.store_read(0, WORDS) == [0] * WORDS
    if clock == 48:
        b.host.manchester_rx_clock(48, follow=True)
    rx = StoreEthernet(b.host, TX, RX, TD, RD, pulse_log2=None)
    rx.listen()
    raw = packet(65)
    assert drain(b, line, rx, raw) == (raw, True)
    assert b.model.ptr == 34
    assert b.model.ahead == 0
    if observe:
        assert mem.reads[-1] == 34 and not mem.early


@pytest.mark.parametrize("reported", [0, 1 << 31])
def test_refuse_missing_or_stuck_stream(reported):
    from clear import clear_at_power_on

    bench = Bench()
    bus = bench.host.bus
    original = bus.read
    before = control(bench.host)

    def status(addr):
        value = original(addr)
        return reported if addr == R.STREAM_RX else value

    bus.read = status
    with pytest.raises(RuntimeError):
        clear_at_power_on(bench.host)
    bus.read = original
    assert control(bench.host) == before
