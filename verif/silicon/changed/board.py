# MicroPython on a dedicated, freshly powered Pico W.
from machine import mem32, disable_irq, enable_irq, freq
from time import sleep_us

B = 0x50200000
SM = B + 200
IM = B + 72
RST = 0x4000c000


def setup(i, start, div, execute, shift, pin, init):
    r = SM + 24*i
    mem32[B] = 16 << i
    mem32[r+4] = 31 << 12
    mem32[r+8] = 1 << 31
    mem32[r+8] = 0
    if not i:
        for base in (0, 5):
            mem32[r+20] = 5 << 26 | base << 5
            mem32[r+16] = 0xe000
            mem32[r+16] = 0xe080 | (6 if not base else 0)
    mem32[r+20] = 0
    for op in (0xe020, 0xe040, 0xa0e3):
        mem32[r+16] = op
    mem32[B] = 16 << i
    for op in init:
        mem32[r+16] = op
    mem32[r+16] = start
    mem32[r] = div << 8
    mem32[r+4] = execute
    mem32[r+8] = shift
    mem32[r+20] = pin


def fast():
    # SM1 waits for GPIO2 high, then raises GPIO1. SM2 samples both.
    for j, op in enumerate((0x2082, 0xe001, 30, 0x4002)):
        mem32[IM+112+4*j] = op
    setup(1, 28, 256, 30 << 12, 0, 1 << 26 | 1 << 5, ())
    setup(2, 31, 256, 31 << 12 | 31 << 7, 0x80010000, 1 << 15, ())
    mem32[B] = 0x707
    sleep_us(20)
    mem32[B] = 0
    if mem32[B+12] >> 20 & 15 != 8:
        raise ValueError("short sample")
    return "".join(["%08x" % (mem32[B+40] & 0xffffffff) for _ in range(8)])


def trial(c):
    words, start, div, execute, shift, pin, init, tx, late, drain, feed = c
    mem32[B+48] = 255
    for j, op in enumerate(words):
        mem32[IM+4*j] = op
    setup(0, start, div or 65535*256, execute, shift, pin, init)
    for word in tx[:-1] if late else tx:
        mem32[B+16] = word
    if div:
        return fast()
    if feed:
        setup(1, 0, 256, 31 << 12, 0, 2 << 26 | feed << 5, ())
        mem32[SM+40] = 0xe083
    trace = []
    for t in range(28):
        if feed:
            mem32[SM+40] = 0xe000 | ((t & 1) << 1) | ((0x66999966 >> t) & 1)
        if late and t == late:
            mem32[B+16] = tx[-1]
        if drain and t == drain and mem32[B+12] & 0xf0:
            discarded = mem32[B+32]
        mem32[B+48] = 1
        token = disable_irq()
        try:
            mem32[B] = 0x101
            mem32[B] = 0
        finally:
            enable_irq(token)
        trace.append("%02x%02x%02x%x" % (
            mem32[SM+12] | (mem32[B+48] & 1) << 5,
            mem32[B+12] & 255, mem32[B+60] & 255, mem32[B+64] & 15))
    return "".join(trace)


def pristine():
    if freq() != 125000000:
        raise ValueError("expected stock 125 MHz")
    for off in (0, 8, 12, 48, 56, 60, 64, 0x12c, 0x130, 0x138, 0x13c):
        if mem32[B+off]:
            raise ValueError("PIO0 in use")
    for i in range(4):
        r = SM+24*i
        for off, expected in ((0, 65536), (4, 0x1f000), (8, 0xc0000), (12, 0), (20, 0x14000000)):
            if mem32[r+off] != expected:
                raise ValueError("PIO0 not freshly reset")
    # The instruction memory is not checked. On December 26 it did not read as
    # zeros on a Pico just plugged in, although every register above did. The
    # cases write each word that they run.


def batch(start, cases):
    pristine()
    keep = []
    try:
        for p in (1, 2, 3, 4, 5):
            ctrl, pad = 0x40014004 + 8*p, 0x4001c004 + 4*p
            keep.append((ctrl, mem32[ctrl], pad, mem32[pad]))
            mem32[pad] = (mem32[pad] & 0x33) | 0x44
            mem32[ctrl] = 6
        for j, c in enumerate(cases):
            for repeat in range(2):
                print(start+j, repeat, trial(c))
    finally:
        mem32[B] = 0
        for ctrl, old, pad, value in keep:
            mem32[ctrl] = old
            mem32[pad] = value
        token = disable_irq()
        try:
            mem32[B] = 0
            mem32[RST+0x2000] = 1024
            mem32[RST+0x3000] = 1024
            while not mem32[RST+8] & 1024:
                pass
        finally:
            enable_irq(token)
        pristine()
