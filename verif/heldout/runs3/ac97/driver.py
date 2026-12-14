"""AC-link, fixed-rate stereo, one primary codec. Use on two fresh chips.

Use a common 24.576 MHz oscillator and divider 1. Bypass is only for
synchronous, phase-aligned pads. Configure and preload before starting.
This is an active-link exercise, with RESET# already released.
"""
from pathlib import Path

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

CLK, SYNC, OUT, IN, RESET_N = range(5)
PROGRAMS = assemble(Path(__file__).with_name("ac97.pio").read_text())


def playback_frame(left, right, address=None, value=None):
    """Sixteen MSB-first store words. Raw PCM16. An address alone reads."""
    tag = 0x9800
    command = 0
    if address is not None:
        if not 0 <= address <= 126 or address & 1:
            raise ValueError("expected an even AC '97 register address")
        tag |= 0x4000
        command = address
        if value is None:
            command |= 0x80
        else:
            tag |= 0x2000
    elif value is not None:
        raise ValueError("write needs an address")
    if any(not 0 <= w <= 65535 for w in (left, right, value or 0)):
        raise ValueError("expected 16-bit data")
    # Tag followed by twelve 20-bit slots, including trailing pad bits.
    frame = tag
    for slot in [command << 12, (value or 0) << 4, left << 4, right << 4] + [0] * 8:
        frame = (frame << 20) | slot
    return [(frame >> n) & 65535 for n in range(240, -1, -16)]


def _load(host, programs, divider, name, sm, configure):
    prog = programs[name]
    cfg = SMConfig.for_program(prog).set_clkdiv_int_frac(divider)
    configure(cfg)
    host.load_program(prog, sm)
    host.sm_init(sm, cfg)


def controller(host, frames, divider=1, programs=PROGRAMS):
    """Start full duplex TX and RX. Store halves hold up to 32 frames each."""
    if not 1 <= len(frames) <= 32 or any(len(f) != 16 for f in frames):
        raise ValueError("expected 1..32 frames of 16 words each")
    host.bus.write(R.INPUT_SYNC_BYPASS, (1 << CLK) | (1 << IN))
    _load(host, programs, divider, "frame_sync", 0, lambda c: c.set_set_pins(SYNC, 1))
    _load(host, programs, divider, "duplex", 1, lambda c: c.set_out_pins(OUT, 1)
          .set_in_pins(IN).set_out_shift(False, True, 16).set_in_shift(False, True, 16))
    mask = (1 << SYNC) | (1 << OUT) | (1 << RESET_N)
    host.sm_set_pins(0, 1 << RESET_N, mask)
    host.sm_set_pindirs(0, mask, mask)
    host.store_write(0, [w for f in frames for w in f])
    host.stream_tx(1, 0, 16 * len(frames))
    host.stream_rx(1, 512, 16 * len(frames))
    host.enable_in_sync(0b11)


def recorded(host, count):
    """Read the captured SDATA_IN frames as (tag, slot1, ..., slot12)."""
    if not 1 <= count <= 32:
        raise ValueError("expected 1..32 frames")
    if host.stream_left(rx=True)[1]:
        raise RuntimeError("capture incomplete")
    words = host.store_read(512, 16 * count)
    frames = []
    for i in range(0, len(words), 16):
        data = 0
        for w in words[i + 1:i + 16]:
            data = data << 16 | w
        frames.append((words[i],) + tuple(data >> n & 0xfffff for n in range(220, -1, -20)))
    return frames


def codec(host, samples, divider=1, programs=PROGRAMS):
    """Start BIT_CLK, ADC and register server. Flat register image, no mixer DSP."""
    if not 1 <= len(samples) <= 32 or any(len(s) != 2 for s in samples):
        raise ValueError("expected 1..32 pairs of PCM16 samples")
    if any(not 0 <= w <= 65535 for pair in samples for w in pair):
        raise ValueError("expected 16-bit samples")
    host.bus.write(R.INPUT_SYNC_BYPASS, (1 << SYNC) | (1 << OUT))
    _load(host, programs, divider, "bit_clock", 0, lambda c: c.set_sideset_pins(CLK)
          .set_jmp_pin(SYNC).set_in_pins(OUT).set_in_shift(False, False, 32).set_fifo_join("rx"))
    _load(host, programs, divider, "command", 1, lambda c: c.set_jmp_pin(OUT)
          .set_in_pins(OUT).set_in_shift(False, False, 32).set_out_shift(True, False, 32))
    _load(host, programs, divider, "status_reply", 2, lambda c: c.set_tx_link()
          .set_out_pins(IN, 1).set_set_pins(IN, 1).set_in_shift(False, False, 32)
          .set_out_shift(False, False, 32))
    _load(host, programs, divider, "adc", 3, lambda c: c.set_out_pins(IN, 1)
          .set_set_pins(IN, 1).set_out_shift(False, False, 32))
    mask = (1 << CLK) | (1 << IN)
    host.sm_set_pins(0, 0, mask)
    host.sm_set_pindirs(0, mask, mask)
    registers = [0] * 128
    registers[0x02] = 0x8000
    for address in range(0x10, 0x1a, 2):
        registers[address] = 0x8808
    registers[0x26] = 0x000f
    host.store_write(0, registers)
    host.store_write(128, [w for pair in samples for w in pair])
    host.stream_tx(3, 128, 2 * len(samples))
    host.look_up(2, writes=True)
    host.enable_in_sync(0b1111)


def played(host):
    """Drain the codec's eight-pair playback FIFO before it overflows."""
    pairs = []
    while not host.rx_empty(0):
        word = host.get(0)
        pairs.append((word >> 16, word & 65535))
    return pairs
