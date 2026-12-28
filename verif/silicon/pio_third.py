# Bare Pico W, USB only. random_third.py adds the tested sampler and reader.
from machine import mem32, freq
from time import sleep_us

B, SM = 0x50200000, 0x502000c8
COUNT = 2048
NOP, ON, OFF = 0xa042, 0xe001, 0xe000
LOW, HIGH = 0x1000, 0x1800       # optional one-bit side-set


def case(k):
    # Writer tuple: divider, shiftctrl, initial X, TX, words, status, wrap bottom.
    if k < 0:
        return (256, 0, 0, (), [ON], 0, 1), (256, 0, 0, (), [ON], 0, 16), 1
    state = 0x36470000 + k

    def pick(n):
        nonlocal state
        state = (1664525 * state + 1013904223) & 0xffffffff
        return (state * n) >> 32

    def side(value):
        return (HIGH if value else LOW) | (1 + pick(3)) << 8

    pick(1)
    a, b = 256 + pick(768), 256 + pick(768)
    n = 1 + pick(32)
    mode = k % 8
    flag = pick(8)
    peer = 16 | (flag & 4) | ((flag-1) & 3)
    shift, tx, bottom, status = 1 << 19, (), 1, pick(5)
    child = ON | pick(3) << 8
    right = [NOP | side(0), ON, NOP | side(0), ON]
    if mode == 0:
        # Nine pushes to an eight-word RX queue. The last IN stalls.
        shift = 1 << 31 | 1 << 16 | pick(2) << 18 | (n % 32) << 20
        status = 16 | (1 + pick(8))
        a = 256 + pick(384)
        words = [0x4020 | (n % 32) | side(j % 2) for j in range(8)]
        words.insert(4, 0xa045)
        words += [0xa002, 0x4020 | (n % 32) | side(1)]
    elif mode == 1:
        # Consume all eight joined TX words, then block on an empty OUT.
        shift = 1 << 30 | 1 << 17 | pick(2) << 19 | (n % 32) << 25
        tx = [pick(65536)*65536 + pick(65536) for _ in range(8)]
        status = 1 + pick(8)
        words = [NOP] + [0x6000 | (n % 32) | pick(3) << 8 for _ in range(8)]
        words.insert(5, 0xa045)
        words += [0xa002, 0x6001 | side(0)]
    elif mode == 2:
        # The low five bits of TX jump to slot 6, skipping both SETs.
        tx = (pick(2048)*32 + 6,)
        words = [0x80a0, 0x60a5 | side(1), OFF, ON, 0xa045, 0xa002, 0x4001, 0x8020]
    elif mode == 3:
        # Wrap back to 3 until Y reaches zero. JMP Y-- always falls onto
        # the next word, where JMP !Y exits to the halt or wraps again.
        a = 256 + pick(384)
        bottom = 3
        words = [0xe040 | (2 + pick(4)), NOP | side(1), 0x85 | side(0), 0x61]
    elif mode == 4:
        # WAIT PIN child uses IN_BASE. WAIT GPIO takes the shorter path.
        a = 256
        child = (0x20a0 if pick(2) else 0x2083) | pick(3) << 8
        words = [0xa081 | side(0), ON, 0x4001, 0x8020, OFF]
        right = [NOP | 0x700, ON]
    elif mode == 5:
        # Delayed OUT EXEC child waits for a relative IRQ from SM1.
        a = 256
        child = 0x20d0 | flag
        tx = (child,)
        words = [0x80a0, 0x60f0 | side(1), OFF, ON]
        right = [NOP | 0x700, 0xc000 | peer | side(1), OFF]
    elif mode == 6:
        # Release between ticks. A delayed child marks the next edge.
        a = 512 + pick(512)
        words = [0xc030 | flag | side(1), OFF, 0xa081 | side(0), OFF]
        right = [NOP | pick(5) << 8, 0x20c0 | peer | side(1), OFF]
    else:
        # Simultaneous automatic transfers and delayed OUT EXEC.
        shift |= 0x30000 | (n % 32) << 20 | 16 << 25
        tx = (child, pick(65536), pick(65536))
        words = [NOP, 0x60f0 | side(0), OFF, 0x4020 | (n % 32), 0x6010, 0xa045, 0xa002]
    # SM1 samples SM0 through IN_BASE, branches on its direct pin, and
    # pushes what it saw. A last SET keeps the branch target in bounds.
    right += [0x4001, 0xc0 | (17 + len(right) + 3), 0x4001, 0x8020, ON]
    return (a, shift, child, tx, words, status, bottom), (b, 0, 0, (), right, 0, 16), 1


def setup(i, config):
    div, shift, child, tx, words, status, bottom = config
    start = 1 + 15*i
    pin = 2 + i
    r = SM + 24*i
    ins = r + 16
    assert len(words) <= 13
    for j, word in enumerate([start] + words):
        mem32[B + 0x48 + 4*(start+j)] = word
    mem32[r] = div << 8
    mem32[r + 4] = 1 << 30 | (5-pin) << 24 | (start + len(words)) << 12 | bottom << 7 | status
    mem32[r + 8] = 1 << 31
    mem32[r + 8] = 0
    mem32[r + 20] = 2 << 29 | 1 << 26 | 1 << 20 | (5-pin) << 15 | pin << 10 | pin << 5 | pin
    mem32[B] = 16 << i
    mem32[ins] = OFF
    mem32[ins] = 0xe081
    mem32[B + 16 + 4*i] = child
    mem32[ins] = 0x80a0
    mem32[ins] = 0xa027
    mem32[ins] = 0xe040
    mem32[ins] = 0xa0e3
    mem32[B] = 16 << i
    mem32[ins] = start + 1
    mem32[r + 8] = shift
    for word in tx:
        mem32[B + 16 + 4*i] = word
