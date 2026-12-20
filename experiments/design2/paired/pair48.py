"""One full Ethernet frame in each direction on the same 1,024-word store."""
from mimic import regs
from mimic.store import WORDS
from paced import Paced48, encode


class Pair48:
    """Prepare once after reset, start both transfers and poll until they finish."""

    def __init__(self, host, frame, *, td=4, rd=6, examples):
        data = bytes(frame)
        if len(data) > Paced48.TX_MAX:
            raise ValueError("At most 1514 bytes before the checksum")
        if rd is None:
            raise ValueError("Supply a receive pad")
        self.frame = data.ljust(Paced48.TX_MIN, b"\0")
        bits, words = encode(self.frame)
        port = Paced48(host, td, rd=rd, examples=examples, pulse_ticks=None)
        self._receiver = port.rx
        self._both = (1 << port.GO) | (1 << self._receiver.NEXT)
        self._bus = host.bus
        self._started = False
        self._finished = False
        first = WORDS - len(words)
        host.store_write(first, words)
        host.put(3, bits - 1)
        self._bus.idle(4)  # let the sender take the count
        host.stream_rx(0, 0, self._receiver.WORDS)
        host.stream_tx(3, first, len(words))
        self._bus.idle(12)  # prefetch at least two outgoing words

    def start(self):
        """Release both programs in one write. Never arm the receiver early."""
        if self._started:
            raise RuntimeError("Reset before starting another pair")
        self._started = True
        self._receiver.listening = True
        self._bus.write(regs.IRQ_FORCE, self._both)

    def _status(self, address):
        self._bus.idle(3)
        return self._bus.read(address)

    def poll(self):
        """Return (received frame, checksum verdict) once. Do not reuse the store."""
        if not self._started:
            raise RuntimeError("Start both transfers before polling")
        if self._finished:
            return None
        if self._status(regs.IRQ) & self._both:
            return None
        if self._status(regs.sm_reg(3, regs.SM_ADDR)) != 0:
            return None
        if self._status(regs.sm_reg(0, regs.SM_ADDR)) >= self._receiver._idle:
            return None
        # Both machines have parked. Let the controller drain the last pushes.
        self._bus.idle(16)
        result = self._receiver.poll()
        if result is not None:
            self._finished = True
        return result
