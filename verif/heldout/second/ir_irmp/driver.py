"""IRMP English article, Supported Protocols and IR Protocols in Detail.

Each symbol is (initial receiver level, first duration, second duration)
in microseconds. Zero second duration means no transition. The store
feeds one machine through a whole press, including internal silences.
"""

from mimic.host import SMConfig


def msb(value, width):
    if not 0 <= value < 1 << width:
        raise ValueError((value, width))
    return [(value >> i) & 1 for i in reversed(range(width))]


def lsb(value, width):
    return msb(value, width)[::-1]


def pulse(on, off=0):
    return (0, on, off)


def dark(us):
    return (1, us, 0)


def man(bits, on, off=None):
    """A one starts with light. For S100 the caller reverses polarity."""
    off = on if off is None else off
    return [pulse(on, off) if b else (1, off, on) for b in bits]


def distance(bits, start, on, zero, one):
    head = [pulse(*start)] if start else []
    return head + [pulse(on, one if b else zero) for b in bits] + [pulse(on)]


def inverted(c):
    return lsb(c, 8) + lsb(c ^ 255, 8)


def packet(code, a, c, *, rc6a_toggle=1):
    """One key press. No held-key repeats. RC6A defaults to toggle one, others to zero."""
    if code == "A1TVBOX":
        return man([1, 0] + msb(a, 8) + msb(c, 8), 250, 150)
    if code == "APPLE":
        return distance(lsb(a, 16) + lsb(0xE0, 8) + lsb(c, 8), (9000, 4500), 560, 560, 1690)
    if code == "ACP24":
        # Article's 30 degree example, varying just the low temperature nibble.
        example = "0011001000000111000010001010000000000000000010000000000000000000001111"
        bits = list(map(int, example[:-4])) + msb(c, 4)
        return distance(bits, (390, 950), 390, 950, 13000)
    if code == "B&O":
        frame = [pulse(200, t) for t in (2925, 2925, 15425, 2925)]
        previous = 0
        for b in msb(c, 16):
            frame.append(pulse(200, 6050 if b == previous else (9175 if b else 2925)))
            previous = b
        return frame + [pulse(200, 12300), pulse(200)]
    if code == "BOSE":
        return distance(inverted(c), (1060, 1425), 550, 437, 1425)
    if code == "DENON":

        def frame(command):
            return distance(msb(a, 5) + msb(command, 10), None, 310, 745, 1780)

        return frame(c) + [dark(65000)] + frame(c ^ 1023)
    if code == "FAN":
        return [pulse(1280, 380) if b else pulse(380, 1280) for b in [1] + msb(c, 11)]
    if code == "FDC":
        return distance(lsb(a, 8) + [0] * 16 + inverted(c), (2085, 966), 300, 220, 715)
    if code in ("GRUNDIG", "NOKIA"):
        pre = [pulse(528, 2639), pulse(528, 528)]
        bits = lsb(c, 9) if code == "GRUNDIG" else lsb(c, 8) + lsb(a, 8)
        boundary = pre + man([1] * 9, 528)
        return boundary + [dark(19968)] + pre + man(bits, 528) + [dark(58880), dark(58880)] + boundary
    if code == "IR60":
        pre = [pulse(528, 2639)]
        return pre + man([1, 0, 1, 1, 1, 1], 528) + [dark(22000)] + pre + man(lsb(c, 7), 528)
    if code == "KATHREIN":
        return distance(msb(a, 4) + msb(c, 7), (210, 6218), 210, 1400, 3000)
    if code == "LGAIR":
        check = sum(c >> k for k in (0, 4, 8, 12)) & 15
        return distance(msb(a, 8) + msb(c, 16) + msb(check, 4), (9000, 4500), 560, 560, 1690)
    if code in ("NEC16", "SAMSUNG"):
        nec = code == "NEC16"
        width, on = (8, 560) if nec else (16, 550)
        data = lsb(c, 8) if nec else [0] * 4 + inverted(c)
        first = distance(lsb(a, width), (9000 if nec else 4500, 4500), on, on, 1690 if nec else 1650)
        return first[:-1] + distance(data, (on, 4500), on, on, 1690 if nec else 1650)
    if code == "MERLIN":
        return man([1, 0] + msb(a, 8) + msb(c, 10), 210)
    if code == "NETBOX":
        return [pulse(2400, 800)] + [(b, 800, 0) for b in lsb(a, 3) + lsb(c, 13)]
    if code == "Nikon":
        return distance(msb(c, 2), (2200, 27100), 500, 1500, 3500)
    if code == "NUBERT":
        frame = [pulse(1340, 340) if b else pulse(500, 1300) for b in [1] + msb(c, 10)]
        frame.append(pulse(500))
        return frame + [dark(35000)] + frame
    if code == "PANASONIC":
        prefix = list(map(int, "010000000000010000000001"))
        return distance(prefix + lsb(a, 16) + lsb(c, 16), (3600, 1600), 565, 316, 1140)
    if code == "PENTAX":
        return distance(msb(c, 6), (2200, 27100), 1000, 1000, 3000)
    if code == "RC6A":
        bits = [1] + msb(a, 14) + msb(c, 16)  # system byte above command
        return (
            [pulse(2666, 889)]
            + man([1, 1, 1, 0], 444)
            + man([rc6a_toggle], 889)
            + man(bits, 444)
            + [dark(2666)]
        )
    if code == "RCCAR":
        return distance(lsb(c, 13), (2000, 2000), 600, 900, 450)
    if code == "RCII":
        return [pulse(512, 2560), pulse(1024)] + man(msb(c, 9), 512)
    if code in ("RECS80", "RECS80EXT"):
        ext = code == "RECS80EXT"
        leaders = [pulse(158, 3637)] * 2 if ext else [pulse(158, 7432)]
        return leaders + distance([0] + msb(a, 4 if ext else 3) + msb(c, 6), None, 158, 4902, 7432)
    if code == "RCMM":
        bits = lsb(a, 16) + [0] + lsb(c, 15)
        pauses = (220, 380, 550, 720)
        return (
            [pulse(500, 220)]
            + [pulse(230, pauses[2 * i + j]) for i, j in zip(bits[::2], bits[1::2])]
            + [pulse(230)]
        )
    if code == "ROOMBA":
        frame = [pulse(2790, 930) if b else pulse(930, 2790) for b in [1] + msb(c, 7)]
        return (frame + [dark(18000)]) * 3 + frame
    if code == "S100":
        bits = [1, 1, 0] + msb(a, 5) + msb(c, 7)
        return man([1 - b for b in bits], 889)
    if code in ("RUWIDO", "SIEMENS"):
        na, nc = (9, 7) if code == "RUWIDO" else (11, 10)
        return man([1] + msb(a, na) + msb(c, nc) + [1 - (c & 1)], 275)
    if code == "TELEFUNKEN":
        return distance(msb(c, 15), (600, 1500), 600, 600, 1500)
    if code == "THOMSON":
        return distance(msb(a, 4) + [0] + msb(c, 7), None, 550, 2000, 4500)
    raise ValueError(code)


TICK = 5


def encode(level, first, second):
    n = round(first / TICK)
    if not second:
        if not 8 <= n < 1 << 14:
            raise ValueError(first)
        return [level | 2 | ((n - 8) << 2)]
    m = round(second / TICK)
    if not (4 <= n < 1 << 14 and 7 <= m < 1 << 16):
        raise ValueError((first, second))
    return [level | ((n - 4) << 2), m - 7]


def send(host, prog, pin, hz, symbols, sm=0):
    """Reserve the TX stream and store from word zero. Start from idle."""
    words = [w for s in symbols for w in encode(*s)] + encode(*dark(1000))
    if len(words) >= 1024:
        raise ValueError("packet too long")
    host.load_program(prog, sm)
    cfg = SMConfig.for_program(prog)
    cfg.set_out_pins(pin, 1).set_out_shift(True, False, 32).set_fifo_join("tx")
    cfg.set_clkdiv(hz * TICK / 1e6)
    host.sm_init(sm, cfg)
    host.sm_set_pins(sm, 1 << pin, 1 << pin)
    host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
    host.store_write(0, words)
    host.stream_tx(sm, 0, len(words))
    host.set_enabled(1 << sm)
