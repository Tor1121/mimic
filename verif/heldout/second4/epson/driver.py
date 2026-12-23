"""One autonomous Epson press. Start on a reset Mimic with pads 12..15 free."""
from pathlib import Path

from mimic import regs
from mimic.asm import assemble
from mimic.host import SMConfig

ENV, IR, DONE, DETECTED = 12, 13, 14, 15
TIMEOUT = 62_499              # 62,500 four-microsecond samples
SOURCE = Path(__file__).with_name("epson.pio").read_text()


def programs(mhz, source=SOURCE):
    if mhz not in (8, 40):
        raise ValueError("supported chip clocks are 8 and 40 MHz")
    return assemble(source.replace(".define mhz 40", f".define mhz {mhz}"))


def frame(device, first, command, second, subdevice):
    data = device | first << 8 | command << 10 | second << 16 | subdevice << 18
    # A 1 extends a run by a unit. Bit 0 (leader space) and bit 27
    # (trailing mark) stay zero. Send low dibit first in every field.
    flags = (0b01, 0b10, 0b00, 0b11)
    return sum(flags[data >> pos & 3] << (pos + 1) for pos in range(0, 26, 2))


def words(D, S, OBC, T1, T2, F1, F2):
    for v, width in zip((D, S, OBC, T1, T2, F1, F2), (8, 8, 6, 2, 2, 2, 2)):
        if not 0 <= v < 1 << width:
            raise ValueError("Epson field out of range")
    hold = frame(D, T1, OBC, T2, S)
    release = frame(D, F1 ^ 3, OBC, F2 ^ 3, S)
    # Gap loop takes 25 us per trip, plus 25 us outside it.
    return [hold, 75000 // 25 - 2] * 2 + [release, (1 << 16) | (250000 // 25 - 2)]


def start(host, progs, mhz, fields, receive=True):
    def config(sm, name):
        host.load_program(progs[name], sm)
        return SMConfig.for_program(progs[name])

    # The burst oscillator samples the internal envelope one clock later.
    host.bus.write(regs.SYSCFG, 1)
    host.bus.write(regs.INPUT_SYNC_BYPASS, 1 << ENV)
    tx = config(0, "epson").set_clkdiv(mhz).set_set_pins(ENV, 3)
    tx.set_out_shift(True, False, 28).set_fifo_join("tx")
    host.sm_init(0, tx)
    osc = config(1, "carrier").set_set_pins(IR, 1)
    host.sm_init(1, osc.set_in_pins(ENV).set_jmp_pin(ENV))
    for word in words(**fields):
        host.put(0, word)

    if receive:
        detector = config(2, "detect").set_clkdiv(mhz)
        detector.set_in_pins(IR).set_set_pins(DETECTED, 1)
        detector.set_watchdog_ticks(progs["detect"].public["quiet"], 17)
        host.sm_init(2, detector)
        timer = config(3, "measure").set_clkdiv(2 * mhz)
        host.sm_init(3, timer.set_in_pins(DETECTED).set_jmp_pin(DETECTED))
        host.put(3, TIMEOUT)
        host.stream_rx(3, 0, 90)
    host.enable_in_sync(15 if receive else 3)


def received(host):
    """Recover three frames from the pulse detector's run counts."""
    if host.stream_left(rx=True) != (0, False) or not host.rx_empty(3):
        raise ValueError("incomplete or excess RX data")
    raw = host.store_read(0, 90)
    frames = []
    for offset in range(0, 90, 30):
        counts = raw[offset:offset + 30]
        spans = [4 * (TIMEOUT - x if i % 2 else x) for i, x in enumerate(counts)]
        units = [(t + 288) // 577 for t in spans[:-1]]
        if (units[:2] != [4, 1] or units[-1] != 1
                or any(abs(u * 577 - t) > 40 for u, t in zip(units, spans))):
            raise ValueError("bad RX framing or pulse width")
        if offset < 60:
            if abs(spans[-1] - 75000) > 40:
                raise ValueError("bad RX hold gap")
        elif counts[-1] != 0xffff:
            raise ValueError("no RX release timeout")
        symbols = {(2, 1): 0, (1, 2): 1, (1, 1): 2, (2, 2): 3}
        data = sum(symbols[pair] << (2 * i)
                   for i, pair in enumerate(zip(units[2:28:2], units[3:28:2])))
        frames.append(data)
    a, b, end = frames
    if a != b or (a ^ end) & ~(3 << 8 | 3 << 16):
        raise ValueError("inconsistent RX frames")
    return dict(D=a & 255, S=a >> 18, OBC=a >> 10 & 63, T1=a >> 8 & 3,
                T2=a >> 16 & 3, F1=~end >> 8 & 3, F2=~end >> 16 & 3)
