"""Capture a bounded burst on machine 0 and read it back after the last frame."""
from pathlib import Path
from typing import NamedTuple

from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.store import WORDS


class Frame(NamedTuple):
    raw: bytes      # whole bytes received, including any FCS, up to the limit
    good: bool      # aligned, long enough, complete and CRC matched
    over: bool      # one or more bits beyond the configured maximum


def decode(words, count, limit):
    """Each trailer gives the location of the one before it. There is no magic byte."""
    frames = []
    end = len(words)
    for _ in range(count):
        if end < 2:
            raise ValueError("Missing trailer")
        tag = words[end - 1]
        left = tag >> 2
        over = left == 0x3fff
        bits = 8 * limit - (0 if over else left)
        start = end - 2 - bits // 16
        if bits < 0 or start < 0:
            raise ValueError("Impossible length")
        data = bytearray()
        for word in words[start:end - 2]:
            data.extend(word.to_bytes(2, "little"))
        tail = bits % 16
        if tail >= 8:
            data.append((words[end - 2] >> (16 - tail)) & 255)
        good = bool(tag & 1 and bits >= 512 and bits % 8 == 0 and not over)
        frames.append(Frame(bytes(data), good, over))
        end = start
    if end:
        raise ValueError("Extra words")
    return list(reversed(frames))


class Burst:
    """Start after reset. Reserves machine 0, the receive stream, coder, CRC and IRQ 5."""
    DONE = 1 << 5

    def __init__(self, host, rd, *, mhz=40):
        if mhz == 48:
            host.manchester_rx_clock(48, follow=True)
        elif mhz != 40:
            raise ValueError("Choose 40 or 48 MHz")
        self.host = host
        self.count = 0
        program = assemble(Path(__file__).with_name("burst_rx.pio").read_text())["burst_rx"]
        host.load_program(program, 0)
        self.cfg = cfg = SMConfig.for_program(program)
        cfg.set_jmp_pin(R.VPIN_LINE).set_set_pins(R.VPIN_CRC_LSB, 1).set_in_pins(R.VPIN_CRC_OK)
        cfg.set_in_shift(True, True, 16).set_out_shift(True, False, 32)
        cfg.set_host_width(16, rx_top=True).set_clkdiv_int_frac(1).set_crc().set_coder()
        cfg.set_watchdog_ticks(program.public["tail"], (mhz + 4) // 5)
        host.crc_config(0, 32, 0x04C11DB7, residue=0xC704DD7B, init_ones=True)
        host.coder_config(nrzi=False, stuff=0, idle=0, pair=rd, manchester=True)

    def arm(self, count, limit=64, start=0):
        """Limit includes the four FCS bytes. Reserve space for the worst case."""
        if self.count:
            raise RuntimeError("Read or cancel the previous burst first")
        if any(type(x) is not int for x in (count, limit, start)):
            raise ValueError("Use integer counts and addresses")
        if limit % 2 or not 64 <= limit <= 1518:
            raise ValueError("Use an even byte limit from 64 to 1518")
        reserve = count * (limit // 2 + 2)
        if not 1 <= reserve < WORDS or not 0 <= start < WORDS:
            raise ValueError("Burst must fit in one receive stream")
        h = self.host
        h.sm_init(0, self.cfg)
        h.bus.write(R.IRQ, self.DONE)
        h.put(0, count - 1)
        h.put(0, limit * 8)
        h.stream_rx(0, start, reserve)
        self.count, self.limit, self.start, self.reserve = count, limit, start, reserve
        h.set_enabled(1)

    def cancel(self):
        """Discard the pending burst, including an incomplete frame."""
        if self.count:
            h = self.host
            h.set_enabled(1, False)
            h.bus.write(R.STREAM_RX, 0)
            h.sm_restart(1)
            h.sm_exec(0, isa.encode_set(isa.SET_PINS, 0))
            h.bus.write(R.IRQ, self.DONE)
            self.count = 0

    def read(self):
        """Return None until all requested frames have ended, then return them once."""
        h = self.host
        if not self.count or not h.bus.read(R.IRQ) & self.DONE:
            return None
        h.bus.idle(4)
        if not h.rx_empty(0):
            raise RuntimeError("Unfinished receive stream")
        left, _ = h.stream_left(rx=True)
        words = h.store_read(self.start, self.reserve - left)
        frames = decode(words, self.count, self.limit)
        self.cancel()
        return frames
