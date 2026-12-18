"""Finite, host-free capture on a quiet store bus. Arm and finish between
transactions. Both streams and the low store words belong to this capture.
"""
from .. import regs as R


class Capture:
    def __init__(self, host, rx, count, tx=None, replies=()):
        # RX starts at zero and cannot wrap, so its next address counts
        # completed writes. Each 16-bit TX word fills both FIFO halves.
        bus = host.bus
        if not 1 <= count <= 1023 or count + len(replies) > 1024:
            raise ValueError("need 1..1023 RX words and room for the replies")
        if bus.read(R.STREAM_RX) >> 31 or bus.read(R.STREAM_TX) >> 31:
            raise RuntimeError("store stream already active")
        if not host.rx_empty(rx) or (tx is not None and not host.tx_empty(tx)):
            raise RuntimeError("empty the queues before arming")
        self.host, self.rx, self.tx = host, rx, tx
        self.stall = 1 << (R.FDEBUG_RXSTALL_LSB + rx)
        bus.write(R.FDEBUG, self.stall)
        if replies:
            bus.write(R.STORE_PTR, count)
            for byte in replies:
                bus.write(R.STORE_DATA, byte << 8)
            end = (count + len(replies)) % 1024
            bus.write(R.STREAM_TX, (1 << 31) | (tx << 28) | (end << 16) | count)
        bus.write(R.STREAM_RX, (1 << 31) | (rx << 28) | (count << 16))
        bus.idle(16)                     # prefill before CS or START

    def finish(self):
        host = self.host
        bus = host.bus
        bus.idle(64)                     # let outstanding FIFO accesses retire
        size = bus.read(R.STREAM_RX) & 1023
        bus.write(R.STREAM_RX, 0)
        if self.tx is not None:
            bus.write(R.STREAM_TX, 0)
            bus.idle(4)
            if self.tx != self.rx:
                host.sm_clear_fifos(self.tx)
        overflow = not host.rx_empty(self.rx) or bus.read(R.FDEBUG) & self.stall
        host.sm_clear_fifos(self.rx)
        if overflow:
            raise OverflowError("capture exceeded the store reservation or stalled")
        bus.write(R.STORE_PTR, 0)
        return [bus.read(R.STORE_DATA) for _ in range(size)]
