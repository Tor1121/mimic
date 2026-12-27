# Bare, freshly powered RP2040 only. No GPIO or pad writes.
from machine import mem32, disable_irq, enable_irq, freq
from time import sleep_us

B = 0x50200000
SM = B+200
IM = B+72
RST = 0x4000c000
# Actions include the exact boundary at 8, overshoot, and encoded zero.
OPS = (0x6023, 0x6028, 0x6069, 0x6020, 0x4023, 0x4048, 0x4069, 0x4020,
       0x8020, 0x8060, 0x8000, 0x80a0, 0x80e0, 0x8080,
       0xa082, 0xa0c1, 0x2040, 0xc020, 0xe025, 0x0026)
# Use OUT X instead of OUT Y so the child in Y always remains valid.
# profile = TX preload, RX preload, auto mask, pre-shift, wrap, delay,
#           side, child, stopped relief after tick two
PROFILES = (
    (4, 0, 3, 0, 0, 0, 0, 0x6069, 0),
    (1, 3, 3, 0, 1, 0, 0, 0x4029, 0),
    (0, 4, 3, 0, 0, 0, 0, 0x80a0, 1),
    (0, 0, 0, 0, 1, 0, 1, 0x8020, 1),
    (4, 4, 0, 0, 0, 0, 0, 0x4029, 1),
    (2, 1, 3, 3, 1, 0, 1, 0x6069, 0),
    (2, 3, 3, 3, 0, 1, 0, 0x2040, 1),
    (1, 4, 1, 0, 1, 1, 1, 0x8020, 1),
    (4, 0, 2, 0, 0, 1, 1, 0x6069, 0),
    (0, 4, 3, 3, 1, 0, 0, 0x80a0, 1),
)
SIZE = (len(OPS)+1)*len(OPS)
COUNT = SIZE*len(PROFILES)
TICKS = 9


def setup(k, fast):
    p, j = divmod(k, SIZE)
    a, b = divmod(j, len(OPS))
    tx, rx, auto, pre, wrap, delay, side, child, relief = PROFILES[p]
    first = OPS[a] if a < len(OPS) else 0x60f0
    mem32[B] = 0x30
    mem32[B+48] = 255
    for i in range(2 if fast else 1):
        r = SM+24*i
        mem32[r+20] = 0
        mem32[r+4] = 31 << 12
        mem32[r+8] = 1 << 31
        mem32[r+8] = 0xc0000
        mem32[r] = (1 if fast else 65535) << 16
    # MOV EXEC always reads Y. OUT EXEC is first and uses an intact OSR.
    mem32[B+16] = child
    for w in (0x80a0, 0xa047, 0xe020 | (5 if p & 1 else 0)):
        mem32[SM+16] = w
    for _ in range(rx):
        mem32[SM+16] = 0x8020
    if pre and first != 0x60f0:
        mem32[SM+16] = 0x6063
        mem32[SM+16] = 0x4023
    for _ in range(tx):
        mem32[B+16] = 0x5aa533cc
    if relief:
        mem32[B+52] = 1
    mem32[IM+12] = first | delay << 8
    at = 0 if wrap else 4
    mem32[IM+4*at] = OPS[b]
    mem32[IM+4*(at+1)] = 0xc006
    mem32[IM+4*(at+2)] = at+2
    mem32[IM+24] = 6
    mem32[SM+16] = 3
    mem32[SM+4] = (3 if wrap else 31) << 12
    mem32[SM+20] = side << 29  # side-set zero, no pins muxed to PIO
    mem32[SM+8] = 8 << 25 | 8 << 20 | auto << 16 | 0xc0000
    if fast:
        # Deadline probe. WAIT low succeeds only before IRQ6 is set.
        mem32[IM+116] = 0xa042 | (2+delay) << 8
        mem32[IM+120] = 0x2046
        mem32[IM+124] = 31
        mem32[SM+40] = 29
    return relief


def trial(k):
    relief = setup(k, False)
    trace = 0
    for t in range(TICKS):
        if relief and t == 2:
            mem32[B+48] = 1
            levels = mem32[B+12]
            if not levels & 15:
                mem32[B+16] = 0x11223344
            if levels & 0xf0 == 0x40:
                drained = mem32[B+32]
        token = disable_irq()
        try:
            mem32[B] = 0x101
            mem32[B] = 0
        finally:
            enable_irq(token)
        trace = trace*10 + (mem32[SM+12] & 31)
    levels = mem32[B+12] & 255
    irq = mem32[B+48]
    fast = 0
    if k % 5 == 0:
        setup(k, True)
        mem32[B] = 0x303
        sleep_us(10)
        mem32[B] = 0
        fast = (mem32[SM+36] << 8) | mem32[SM+12]
    return "%09d %d %d %d" % (trace, levels, irq, fast)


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
    # Reading SM_INSTR at each PC checks even programs disabled at PC 0.
    try:
        for j in range(32):
            mem32[SM+16] = j
            if mem32[SM+16]:
                raise ValueError("PIO0 instruction memory occupied")
    finally:
        mem32[SM+16] = 0


def batch(ids):
    pristine()
    try:
        for k in ids:
            for repeat in range(2):
                print(k, repeat, trial(k))
    finally:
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
