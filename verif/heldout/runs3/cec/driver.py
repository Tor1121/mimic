"""Single-wire CEC link. Pass the programs assembled from cec.pio and a StoreHost."""
from mimic import regs as R
from mimic.host import SMConfig


def _load(host, sm, prog, pin, hz, tick_rate):
    if not 0 <= pin < 8:
        raise ValueError("CEC needs a bidirectional pad")
    host.load_program(prog, sm)
    cfg = SMConfig.for_program(prog)
    cfg.set_in_pins(pin).set_jmp_pin(pin).set_set_pins(pin, 1)
    cfg.set_clkdiv(hz / tick_rate)
    return cfg


class Initiator:
    """SM0, flags 0/1, TX stream from store address 0. One attempt at a time."""

    def __init__(self, host, programs, pin, hz=40_000_000):
        self.host = host
        cfg = _load(host, 0, programs["cec_tx"], pin, hz, 10_000)
        self.cfg = cfg.set_out_shift(False, False, 9).set_in_shift(False, False, 32)
        host.sm_init(0, cfg)
        host.sm_set_pindirs(0, 0, 1 << pin)
        host.sm_set_pins(0, 0, 1 << pin)
        self.busy = False

    def start(self, frame, gap="new"):
        """Header first, then optional opcode and up to 15 operands. A single
        header is a poll. Use 'same' for an immediate follow-up, 'retry' for
        a failed attempt, 'new' when taking the bus as a new initiator."""
        frame = bytes(frame)
        if not 1 <= len(frame) <= 17:
            raise ValueError("expected a header and at most 16 data blocks")
        if self.busy:
            raise RuntimeError("finish the previous attempt first")
        # CEC Table 4. One loop takes 200 us, twelve loops per bit time.
        pairs = 12 * {"new": 5, "same": 7, "retry": 3}[gap]
        broadcast = (frame[0] & 15) == 15
        words = []
        for index, byte in enumerate(frame):
            last = index == len(frame) - 1
            words.append(byte << 8 | last << 7 | broadcast << 6 | last << 5)
        h = self.host
        h.store_write(0, words)
        h.sm_init(0, self.cfg)       # also discard unused blocks after a NACK
        h.bus.write(R.IRQ, 3)
        h.put(0, pairs - 1)
        h.stream_tx(0, 0, len(words))
        h.set_enabled(1)
        self.busy = True

    def result(self):
        """None while running, True on success, False on conflict or NACK."""
        if not self.busy:
            raise RuntimeError("no pending transmission")
        flags = self.host.bus.read(R.IRQ) & 3
        if not flags:
            return None
        self.host.set_enabled(1, False)
        self.host.bus.write(R.STREAM_TX, 0)
        self.busy = False
        return flags == 1

    def send(self, frame, gap="new", wait=None):
        """Wait for completion. Retry once on failure (CEC 7.1). A simulator
        can pass a short idle callback. A permanently busy bus blocks."""
        frame = bytes(frame)
        for mode in (gap, "retry"):
            self.start(frame, mode)
            while (ok := self.result()) is None:
                if wait is not None:
                    wait()
            if ok:
                return True
        return False


class Follower:
    """SM1 detects starts, SM2 receives every address and ACKs only ours.
    Flag 4 and the RX stream are reserved. Buffer 512 blocks at a time."""
    BASE = 32
    CAPACITY = 512

    def __init__(self, host, programs, pin, address, hz=40_000_000):
        if not 0 <= address < 15:
            raise ValueError("need an individual logical address")
        self.host = host
        detect = _load(host, 1, programs["cec_start"], pin, hz, 20_000)
        host.sm_init(1, detect)
        prog = programs["cec_rx"]
        cfg = _load(host, 2, prog, pin, hz, 10_000)
        cfg.set_in_shift(False, False, 32).set_out_pins(pin, 1).set_out_shift(True, False, 32)
        cfg.set_watchdog(prog.public["idle"], 5)
        host.sm_init(2, cfg)
        host.sm_set_pindirs(2, 0, 1 << pin)
        host.sm_set_pins(2, 0, 1 << pin)
        host.bus.write(R.IRQ, 1 << 4)
        host.put(2, address)
        host.stream_rx(2, self.BASE, self.CAPACITY)
        host.enable_in_sync(6)
        self.read = 0
        self.partial = None

    def frames(self):
        """New complete frames, including observed broadcasts. A fresh
        header discards an interrupted frame. Poll often enough to restart a
        full stream before another four blocks fill the FIFO (96 ms)."""
        left, running = self.host.stream_left(rx=True)
        if self.host.bus.read(R.FDEBUG) & (1 << (R.FDEBUG_RXSTALL_LSB + 2)):
            raise OverflowError("CEC receive FIFO overrun")
        count = self.CAPACITY - left - self.read
        blocks = self.host.store_read(self.BASE + self.read, count)
        self.read += count
        if not running:
            self.host.stream_rx(2, self.BASE, self.CAPACITY)
            self.read = 0
        frames = []
        for word in blocks:
            if word & 0x8000:
                self.partial = bytearray()
            if self.partial is not None:
                self.partial.append((word >> 1) & 255)
                if word & 1:
                    frames.append(bytes(self.partial))
                    self.partial = None
        return frames
