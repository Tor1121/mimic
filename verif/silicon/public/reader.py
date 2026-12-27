# MicroPython, RP2040 Pico W. Run through public_pio.py with USB only.
from machine import mem32, freq, disable_irq, enable_irq
from time import sleep_us

B = 0x50200000
SM = B + 0xc8
IM = B + 0x48


def pins(i, mask, high):
    # Only the owning machine initializes these latches. No shared bits.
    r = SM + 24*i
    for p in range(16):
        if mask >> p & 1:
            mem32[r + 20] = 1 << 26 | p << 5
            mem32[r + 16] = 0xe000 | (high >> p & 1)
            mem32[r + 16] = 0xe081


def setup(i, div, execute, shift, pin, start, init, tx, mask, high):
    r = SM + 24*i
    mem32[B] = 16 << i
    mem32[r + 20] = 0
    mem32[r + 4] = 0
    mem32[r + 8] = 1 << 31
    mem32[r + 8] = 0
    pins(i, mask, high)
    mem32[r + 20] = 0
    for op in (0xe020, 0xe040, 0xa0e3):
        mem32[r + 16] = op
    mem32[B] = 16 << i
    for op in init:
        mem32[r + 16] = op
    mem32[r + 16] = start
    mem32[r] = div << 8
    mem32[r + 4] = execute
    mem32[r + 8] = shift
    mem32[r + 20] = pin
    for word in tx:
        mem32[B + 16 + 4*i] = word


def read_sm(i, levels, tx, joined):
    r = SM + 24*i
    ins, rx = r + 16, B + 32 + 4*i
    out = [mem32[r + 12]]
    for _ in range(levels >> (4 + 8*i) & 15):
        out.append(mem32[rx] & 0xffffffff)
    mem32[r + 20] = 0     # no side-set on the readback instructions
    mem32[r + 8] = 0
    for op in (None, 0xa0c1, 0xa0c2, 0xa0c7):
        if op is not None:
            mem32[ins] = op
        mem32[ins] = 0x8000
        out.append(mem32[rx] & 0xffffffff)
    count = levels >> (8*i) & 15
    if joined:
        # Restoring RX for PUSH flushes joined TX. The occupancy is
        # measured, the remaining data is the known suffix of the preload.
        assert count <= len(tx)
        if count:
            out.extend(tx[-count:])
    else:
        for _ in range(count):
            mem32[ins] = 0x80a0
            mem32[ins] = 0xa0c7
            mem32[ins] = 0x8000
            out.append(mem32[rx] & 0xffffffff)
    return out


def capture(c, stepped):
    (key, program, start, div, execute, shift, pin, init, tx, drive,
     feed, aux, pace, source, width, data, base) = c
    i = key // 10
    n = len(program)
    assert n + len(aux) <= 31 and not drive & feed and drive | feed <= 65535
    mem32[B + 48] = 255
    for j, word in enumerate(program + aux):
        mem32[IM + 4*j] = word
    mem32[IM + 124] = 0x4002
    late = stepped and key % 10 == 3
    preload = (tx[:1] if i == 12 else ()) if late else tx
    checkpoints = []
    setup(0, 65535*256 if stepped else div, execute, shift, pin, start,
          init, preload, drive, drive if i in (34, 92) else 0)
    setup(1, 65535*256 if stepped else pace, (n+len(aux)-1) << 12 | n << 7,
          0x400a0000, width << 20 | source, n, (), data, feed, 0)
    setup(2, 256, 31 << 12 | 31 << 7, 0x80010000, base << 15, 31, (), (), 0, 0)
    if i == 7:
        mem32[SM + 16] = 0x80a0
    if stepped:
        # One tick per divider restart, as in pio_irq_release.py.
        # No pending second tick for another 65535 system clocks.
        for tick in range(96):
            if late and 9 <= tick <= 15:
                checkpoints.extend((mem32[SM + 12], mem32[B + 60] & drive))
            if late and tick == 10:
                for word in tx[len(preload):]:
                    mem32[B + 16] = word
            token = disable_irq()
            try:
                mem32[B] = 0x303
                mem32[B] = 0
            finally:
                enable_irq(token)
    else:
        mem32[B] = 0x707
        sleep_us(100)
        mem32[B] = 0
    levels = mem32[B + 12] & 0xffffff
    state = [levels, mem32[B + 48], mem32[B + 60] & (drive | feed),
             mem32[B + 64] & (drive | feed) & 255, mem32[SM + 60]]
    samples = []
    if not stepped:
        assert levels >> 20 == 8
        mask = ((drive | feed) >> base & 3)*0x55555555
        for _ in range(8):
            samples.append(mem32[B + 40] & mask)
    state += read_sm(0, levels, tx, bool(shift & (1 << 30)))
    state += read_sm(1, levels, data, True)
    return samples, state + checkpoints


def run(c):
    key = c[0]
    i = key // 10
    drive, feed = c[9], c[10]
    assert freq() >= 48000000 and not mem32[B] & 15
    keep = []
    try:
        for p in range(16):
            if not (drive | feed) >> p & 1:
                continue
            ctrl, pad = 0x40014004 + 8*p, 0x4001c004 + 4*p
            keep.append((ctrl, mem32[ctrl], pad, mem32[pad]))
            # Pull low when undriven except for open-drain I2C.
            i2c = i in (12, 13)
            invert = 93 <= i <= 96 and feed >> p & 1
            mem32[pad] = (mem32[pad] & 0x33) | (0x48 if i2c else 0x44)
            mem32[ctrl] = 6 | (int(i2c) << 12) | (int(invert) << 16)
        for trial in range(2):
            trace, fast = capture(c, False)
            _, state = capture(c, True)
            print(key, trial, *trace, *state, "|", *fast)
    finally:
        mem32[B] = 0
        mem32[B + 48] = 255
        for ctrl, old, pad, value in keep:
            mem32[ctrl] = old
            mem32[pad] = value
