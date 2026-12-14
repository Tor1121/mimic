"""One PJDL mode 4 exchange on a 40 MHz Mimic. Call on idle machines."""
import random

from mimic import regs
from mimic.host import SMConfig


def _load(host, sm, prog, pin, div=40, join="none", autopush=False):
    if not 0 <= pin < 8:
        raise ValueError("PJDL needs a bidirectional pad")
    host.set_enabled(1 << sm, False)
    host.load_program(prog, sm)
    c = SMConfig.for_program(prog)
    c.set_in_pins(pin).set_jmp_pin(pin).set_set_pins(pin, 1).set_out_pins(pin, 1)
    c.set_in_shift(True, autopush, 8).set_out_shift(True, False, 32)
    c.set_clkdiv(div).set_fifo_join(join)
    host.sm_init(sm, c)


def send(host, programs, pin, frame, response=False, rng=random, preamble_us=1):
    """SM0 sends one frame. Optionally use SM1 to request a response.
    Keep feeding TX while sending long frames. Returns once queued.
    """
    frame = bytes(frame)
    if not 1 <= len(frame) <= 2**32:
        raise ValueError("invalid frame length")
    if preamble_us != 1 and not 5 <= preamble_us < 6500:
        raise ValueError("invalid preamble")
    _load(host, 0, programs["pjdl_tx"], pin, join="tx")
    host.bus.write(regs.IRQ, 1)
    if response:
        # Timeout = 20 us per byte + 5 us. Put the remainder before
        # the first 16 us cycle. IRQ and setup already cost 3 us.
        cycles, extra = divmod(20 * len(frame), 16)
        if cycles > 1 << 24:
            raise ValueError("response timer overflow")
        _load(host, 1, programs["pjdl_busy"], pin, div=20)
        host.put(1, ((cycles - 1) << 8) | (4 + 2 * extra))
    # One byte (299 us), latency (5 us), then 2..16 us of jitter.
    host.put(0, 151 + rng.randint(1, 8))
    host.put(0, len(frame) - 1)
    host.put(0, 0 if preamble_us == 1 else preamble_us - 4)
    host.enable_in_sync(3 if response else 1)
    for b in frame:
        host.put_blocking(0, b)


def get_response(host):
    """Return the response byte, or None for timeout or a bad pad."""
    word = host.get_blocking(1)
    return None if word == 0xffffffff else word >> 24


def listen(host, programs, pin, length, reply=None):
    """SM2 receives a known number of bytes. SM3 can answer automatically."""
    if not 1 <= length <= 2**32:
        raise ValueError("invalid frame length")
    _load(host, 2, programs["pjdl_rx"], pin, autopush=True)
    host.bus.write(regs.IRQ, 6)
    host.put(2, length - 1)
    if reply is not None:
        if not 0 <= reply <= 255:
            raise ValueError("invalid reply")
        _load(host, 3, programs["pjdl_reply"], pin)
        host.put(3, reply)
    host.enable_in_sync(12 if reply is not None else 4)


def receive(host, length, timeout=1_000_000):
    """Drain as bytes arrive for frames longer than four bytes.
    timeout bounds status polls per byte, including a missing edge.
    """
    result = bytearray()
    for _ in range(length):
        for _ in range(timeout):
            if not host.rx_empty(2):
                result.append(host.get(2) >> 24)
                break
            if host.bus.read(regs.IRQ) & 4:
                raise ValueError("invalid PJDL sync pad")
        else:
            raise TimeoutError("missing PJDL byte")
    return bytes(result)
