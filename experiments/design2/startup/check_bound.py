"""Test all frame lengths at the last two positions of the receive stream."""
from types import SimpleNamespace

from guarded import GuardedEthernet
from mimic import regs as R
from test_ethernet_store_rx import RX


class LastWrite:
    def idle(self, cycles):
        assert cycles == 1

    def read(self, address):
        # The state machine has parked, but the stream might still be busy.
        if address == R.IRQ or address == R.sm_reg(0, R.SM_ADDR):
            return 0
        if address == R.sm_reg(0, R.SM_DBG_X):
            return self.counter
        if address == R.STREAM_RX:
            return self.progress
        raise AssertionError("unexpected read")


def test_boundary():
    bus = LastWrite()
    # Start at the poll with a controlled stream position. Any attempt to
    # stop the stream or set a read pointer before the last write fails.
    port = GuardedEthernet.__new__(GuardedEthernet)
    port.host = SimpleNamespace(bus=bus)
    port._idle = RX[port.RX_PROGRAM].public["idle"]
    port.listening = True
    for bits in range(port.ROOM + 2):
        bus.counter = (port.ROOM - bits) & 0xffffffff
        # Complete halfwords, partial push (even for zero bits), verdict.
        guard = bits // 16 + 2
        assert guard < port.WORDS
        bus.progress = 1 << 31 | port.WORDS << 16 | guard
        assert port.poll_raw() is None
        assert port.listening
        bus.progress += 1
        if guard + 1 == port.WORDS:
            bus.progress &= ~(1 << 31)
        assert port._received_bits() == bits
