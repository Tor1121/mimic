"""Two-frame XMP on an idle Mimic. Times in microseconds unless noted."""

from mimic import regs
from mimic.host import SMConfig

CARRIER, ENVELOPE, DONE = 12, 13, 14
RX_BASE = 128
SPACES = (760, 896, 1032, 1168, 1304, 1449, 1576, 1712,
          1848, 1984, 2120, 2256, 2392, 2528, 2664, 2800)


def checked(first, *rest):
    """Insert a check digit in the second position of an eight-digit group."""
    return (first, (-first - sum(rest)) & 15, *rest)


def press_words(F, D, S, OEM=68):
    if not (0 <= F <= 65535 and all(0 <= n <= 255 for n in (D, S, OEM))):
        raise ValueError("XMP parameter out of range")
    hi, lo = divmod(S, 16)
    first = checked(hi, lo, 15, *divmod(OEM, 16), *divmod(D, 16))
    function = [(F >> shift) & 15 for shift in (12, 8, 4, 0)]
    gaps = []
    for toggle in (0, 8):
        second = checked(hi, toggle, lo, *function)
        gaps.extend(SPACES[n] for n in first)
        gaps.append(13800)
        gaps.extend(SPACES[n] for n in second)
        gaps.append(80400)

    # Nearest 4 MHz ticks to k * 4000/38, k=0..7. Periods 2 and 6
    # take 106 ticks, the other five take 105. Shift right, LSB first.
    words = [0b0100010 | ((gap - 3) << 7) for gap in gaps]
    words[-1] |= 1 << 31
    return words


def start(host, tx, words, clk_hz, rx=None):
    """Preload a press and start. Optional carrier loopback into SM1."""
    if clk_hz < 4_000_000 or clk_hz % 4_000_000:
        raise ValueError("need an integer multiple of 4 MHz")
    host.load_program(tx, 0)
    cfg = SMConfig.for_program(tx).set_clkdiv(clk_hz // 4_000_000)
    cfg.set_set_pins(CARRIER, 3).set_out_shift(True, False, 32)
    host.sm_init(0, cfg)
    host.store_write(0, words, wide=True)
    host.stream_tx(0, 0, len(words), wide=True)

    if rx is not None:
        host.load_program(rx, 1)
        cfg = SMConfig.for_program(rx).set_clkdiv(clk_hz // 2_000_000)
        cfg.set_in_pins(CARRIER).set_jmp_pin(CARRIER).set_out_shift(True, False, 32)
        host.sm_init(1, cfg)
        host.bus.write(regs.SYSCFG, 1 << regs.SYSCFG_LOOPBACK_LSB)
        host.stream_rx(1, RX_BASE, len(words) * 8)
    host.enable_in_sync(3 if rx is not None else 1)


def receive(samples):
    """Recover a press from SM1 low counts, rejecting malformed groups."""
    frames = []
    digits = []
    pulses = 0
    for count in samples:
        low = 32768 - count
        if 10 <= low <= 16:
            pulses += 1
            continue
        if pulses != 7:
            raise ValueError("expected eight carrier pulses")
        pulses = 0
        gap = low - 13  # last carrier low is about 13 us inside the mark
        if len(digits) == 8:
            if abs(gap - 13800) > 100:
                raise ValueError("missing midpoint")
            digits.append(None)
        elif len(digits) == 17:
            if count != 0xffff:
                raise ValueError("missing frame timeout")
            a, b = digits[:8], digits[9:]
            if sum(a) % 16 or sum(b) % 16:
                raise ValueError("bad check digit")
            if a[3] != 15 or a[0] != b[0] or a[2] != b[3]:
                raise ValueError("bad fixed or repeated field")
            fields = dict(F=b[4] << 12 | b[5] << 8 | b[6] << 4 | b[7],
                          D=a[6] << 4 | a[7], S=a[0] << 4 | a[2],
                          OEM=a[4] << 4 | a[5])
            frames.append((b[2], fields))
            digits = []
        else:
            n = min(range(16), key=lambda i: abs(gap - SPACES[i]))
            if abs(gap - SPACES[n]) > 50:
                raise ValueError("unknown digit")
            digits.append(n)
    if pulses or digits or [t for t, _ in frames] != [0, 8] or frames[0][1] != frames[1][1]:
        raise ValueError("incomplete or inconsistent press")
    return frames[0][1]
