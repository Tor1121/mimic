# Bare Pico W, USB only. The host appends the original read_sm and main.
from machine import mem32, freq
from time import sleep_us

B = 0x50200000
SM = B + 0xc8
COUNT = 2048
NOP = 0xa042
ON, OFF = 0xe001, 0xe000
MOV, OUT = 0xa081, 0x60f0            # MOV EXEC,X and OUT EXEC,16
WAIT = 0x2083                         # WAIT 1 GPIO 3


def case(k):
    # (divider in 256ths, shiftctrl, X, TX, program), twice, then window count
    if k == -1:
        return (256, 0, NOP, (), [ON]), (256, 0, NOP, (), [ON]), 1
    state = 0x92510000 + k

    def pick(n):
        nonlocal state
        state = (1664525 * state + 1013904223) & 0xffffffff
        return (state * n) >> 32

    def divider(limit):
        frac = (1, 96, 160, 192, 255, 1 + pick(255), 0, 1 + pick(255))[pick(8)]
        return (1 + pick(limit))*256 + frac

    pick(1)
    mode = k % 8
    flag = pick(8)
    rel = 16 if pick(2) else 0
    idx = rel | flag
    peer = (16 | (flag & 4) | ((flag-1) & 3)) if rel else flag
    parent = OUT if (k // 8) % 2 else MOV
    delay = 0 if (k // 16) % 4 == 0 else 1 + pick(3)
    a, b = divider(4), divider(5)
    child = ON | pick(3) << 8
    # A blocking PULL supplies exactly the intended low 16 bits for OUT.
    prefix = [0x80a0] if parent == OUT else [NOP]
    tx = (child,) if parent == OUT else ()
    shift = 1 << 19
    if mode == 0:
        # Full five delay bits. No side-set on either machine.
        delay = pick(32)
        a = divider(2)
        right = [ON, OFF | pick(32) << 8, ON, OFF]
        b = divider(2)
        left = prefix + [parent | delay << 8, OFF, ON]
    elif mode in (1, 2):
        # The child or a normal instruction waits for SM1's rising edge.
        # Mode 1 always reaches the child before the edge.
        if mode == 1:
            a, b = 256, divider(2)
            child = WAIT | pick(3) << 8
            tx = (child,) if parent == OUT else ()
            left = prefix + [parent | delay << 8, ON, OFF, ON]
        else:
            b = divider(3)
            left = [WAIT] + prefix + [parent | delay << 8, OFF, ON]
        right = [NOP | (10 + pick(6)) << 8, ON]
    elif mode == 3:
        # Acknowledgement between SM0 ticks probes the IRQ release rule.
        a = divider(5)
        right = [NOP | pick(4) << 8, 0x20c0 | peer, ON, OFF]
        left = [0xc020 | idx | pick(3) << 8, ON, OFF] + prefix + [parent | delay << 8, OFF]
    elif mode in (4, 5):
        # Vary ordering. JMP !Y skips just the SET, never the FIFO transfer.
        # SM1 crosses both automatic thresholds twice.
        y = pick(2)
        blocks = [[0xe040 | y, None, ON], [OFF, ON, OFF], prefix + [parent | delay << 8, OFF]]
        left = []
        while blocks:
            for op in blocks.pop(pick(len(blocks))):
                left.append((0x60 | (2 + len(left) + 2)) if op is None else op)
        left.append(OFF)
        n, m = (2, 5, 8, 16, 24, 32)[pick(6)], (3, 7, 12, 16, 31, 32)[pick(6)]
        control = 0xf0000 | (n % 32) << 20 | (m % 32) << 25
        right = [0xe040 | pick(32), 0x4040 | (n % 32), 0x6000 | (m % 32),
                 0x4040 | (n % 32), 0x6000 | (m % 32), ON, OFF]
    else:
        # Slow trains expose carries as individual edges, including beyond 128.
        a, b = divider(20), divider(20)
        delay = pick(2)
        child = ON
        tx = (child,) if parent == OUT else ()
        left = prefix + [parent | delay << 8, OFF, ON, OFF, ON, OFF]
        right = [ON, OFF, ON, OFF, ON, OFF, ON, OFF, ON, OFF]
    if mode in (4, 5):
        second = (b, control, NOP, (pick(65536), pick(65536), pick(65536)), right)
    else:
        second = (b, 0, NOP, (), right)
    return (a, shift, child, tx, left), second, 2 if mode >= 6 else 1


def setup(i, config):
    div, shift, child, tx, words = config
    start = 1 + 15*i
    pin = 2 + i
    r = SM + 24*i
    ins = r + 16
    assert len(words) <= 13
    for j, word in enumerate([start] + words):
        mem32[B + 0x48 + 4*(start+j)] = word
    mem32[r] = div << 8
    mem32[r + 4] = (start + len(words)) << 12 | start << 7
    mem32[r + 8] = 1 << 31
    mem32[r + 8] = 0
    mem32[r + 20] = 1 << 26 | 1 << 20 | pin << 5 | pin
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


def window(pair, later):
    mem32[B + 48] = 255
    setup(0, pair[0])
    setup(1, pair[1])
    r = SM + 48
    mem32[B + 0x48] = 0x4002
    # SET X,3 [3] then JMP X--,31 [30] four times. 4 + 4*31 = 128.
    # At 31 the untaken branch falls through to 0, which wraps to itself.
    mem32[B + 0x48 + 4*30] = 0xe323
    mem32[B + 0x48 + 4*31] = 0x1e5f
    mem32[r] = 1 << 16
    mem32[r + 4] = 0
    mem32[r + 8] = 0
    mem32[r + 8] = 0x80010000
    mem32[r + 20] = 2 << 15
    mem32[B] = 64
    mem32[r + 16] = 30 if later else 0
    mem32[B] = 0x707
    sleep_us(20)
    mem32[B] = 0
    levels = mem32[B + 12] & 0xffffff
    out = [levels, mem32[B + 48], mem32[B + 60] & 12, mem32[B + 64] & 12, mem32[r + 12]]
    for _ in range(levels >> 20):
        out.append(mem32[B + 40] & 0xffffffff)
    return out + read_sm(0, levels) + read_sm(1, levels)


def one(pair):
    result = window(pair, False)
    if pair[2] == 2:
        result += window(pair, True)
    return result
