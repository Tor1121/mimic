# SPDX-License-Identifier: Apache-2.0
"""MicroPython on an otherwise idle RP2040. Run once after a fresh boot.

    mpremote connect /dev/ttyACM0 run on_pico.py > readings.txt

No jumpers. This replaces instruction memory and state in PIO0. Leave PIO0
unused before the run. No GPIO is switched to PIO0. Read the block's own
output latches. A separate host script checks results against predictions.
"""

# Byte offsets from PIO0 in the RP2040 register table.
CTRL, FSTAT, FDEBUG, FLEVEL = 0x00, 0x04, 0x08, 0x0c
TX0, TX1, RX0, RX1 = 0x10, 0x14, 0x20, 0x24
IRQ, FORCE, OUT, OE, INFO, MEM = 0x30, 0x34, 0x3c, 0x40, 0x44, 0x48
CLK0, EXEC0, SHIFT0, PC0, CMD0, PINS0 = 0xc8, 0xcc, 0xd0, 0xd4, 0xd8, 0xdc
CLK1, EXEC1, SHIFT1, PC1, CMD1, PINS1 = 0xe0, 0xe4, 0xe8, 0xec, 0xf0, 0xf4
DEFAULT, RIGHT = 0x1f000, 0xc0000
STICKY, INLINE, OPTIONAL = 1 << 17, 1 << 18, 1 << 30
SET, DIR, PULL, PUSH = 0xe000, 0xe080, 0x80a0, 0x8000
PUT, PUTDIR, NOP = 0x6000, 0x6080, 0xa042


def mapping(width=2, base=0, small=2, at=0, side=0):
    return (side << 29) | (small << 26) | (width << 20) | (at << 5) | base


def fresh(b):
    # No program running, scratch FIFOs flushed. Clear all internal pad
    # latches even after a width probe, without changing any pad mux.
    w = b.write
    w(CTRL, 0)
    w(CTRL, 0x30)
    for clk in (CLK0, CLK1):
        w(clk, 1 << 16)
        w(clk + 4, DEFAULT)
        w(clk + 8, RIGHT | (1 << 31))
        w(clk + 8, RIGHT)
    w(IRQ, 0xff)
    w(FDEBUG, 0x0f0f0f0f)
    w(PINS0, mapping(32))
    w(CMD0, 0xa0e3)      # mov osr, null
    w(CMD0, PUTDIR)      # out pindirs, 32
    w(CMD0, 0xa003)      # mov pins, null
    w(PINS0, mapping(4, small=4))
    w(PINS1, mapping())


def pins(b):
    return ((b.read(OE) & 255) << 8) | (b.read(OUT) & 255)


def shift(b, value, cmd=PUT | 4):
    b.write(TX1, value)
    b.write(CMD1, PULL)
    b.write(CMD1, cmd)


def stopped(b, record):
    """These questions use only direct instructions with both machines off."""
    w, r = b.write, b.read
    fresh(b)
    w(EXEC1, DEFAULT | STICKY | INLINE | (31 << 19))
    record("readback", r(EXEC1))
    w(EXEC1, DEFAULT | INLINE | (2 << 19))
    w(CMD0, SET | 9)
    w(CMD0, DIR | 6)
    record("plain", pins(b))
    shift(b, 2)
    record("suppress", pins(b))
    shift(b, 6)
    record("outside-mask", pins(b))
    w(EXEC1, DEFAULT | INLINE | (31 << 19))
    shift(b, 0x80000001, PUT)
    record("bit31", pins(b))
    shift(b, 0x80000002)
    record("above-shift", pins(b))

    fresh(b)
    special = DEFAULT | STICKY | INLINE | (2 << 19)
    w(EXEC1, special)
    shift(b, 6)
    w(CMD0, SET | 1)
    record("stopped", pins(b))
    shift(b, 1)
    record("idle-latch", pins(b))
    w(CMD0, SET | 1)
    record("release", pins(b))
    shift(b, 6)
    w(CTRL, 0x20)        # SM1 restart
    record("restart-latch", pins(b))
    w(CMD0, SET | 3)
    record("restart", pins(b))
    w(CMD1, SET | 1)     # Auxiliary bit 2 is low in this SET.
    record("set", pins(b))
    w(CMD0, SET | 2)
    record("hold-set", pins(b))
    w(CMD1, 0xe022)      # set x, 2
    w(CMD1, 0xa001)      # mov pins, x
    record("mov", pins(b))
    w(CMD0, SET | 1)
    record("hold-mov", pins(b))
    shift(b, 6, PUTDIR | 4)
    w(CMD0, SET | 1)
    w(CMD0, DIR | 3)
    record("hold-dirs", pins(b))
    shift(b, 1, PUTDIR | 4)
    w(CMD0, DIR | 3)
    record("release-dirs", pins(b))
    w(CMD1, DIR | 2)
    w(CMD0, DIR | 1)
    record("hold-setdirs", pins(b))
    w(CMD1, SET | 3)
    w(CMD0, DIR | 1)
    w(CMD0, SET | 1)
    record("switch-plane", pins(b))

    fresh(b)
    w(PINS1, mapping(base=2))
    w(EXEC1, DEFAULT | STICKY)
    w(CMD1, SET | 1)
    shift(b, 0xa6, PUT | 8)
    w(CMD0, SET | 3)
    record("replace-mask", pins(b))
    w(PINS1, mapping(8))
    w(CMD0, SET | 0)
    record("remap", pins(b))
    fresh(b)
    w(EXEC1, DEFAULT | STICKY)
    w(CMD1, SET | 13)
    w(PINS1, mapping(small=4, at=4))
    w(CMD0, SET)
    record("set-remap", pins(b))
    fresh(b)
    w(EXEC1, DEFAULT | STICKY)
    w(CMD1, SET | 2)
    w(EXEC1, DEFAULT)
    w(CMD0, SET | 1)
    w(EXEC1, DEFAULT | STICKY)
    w(CMD0, SET | 3)
    record("toggle", pins(b))

    fresh(b)
    w(CMD1, SET | 1)
    w(EXEC1, DEFAULT | STICKY)
    w(CMD0, SET | 3)
    record("enable-after-write", pins(b))
    w(EXEC1, special)
    shift(b, 6)
    w(EXEC1, DEFAULT | STICKY | INLINE | (3 << 19))
    w(CMD0, SET | 3)
    record("reselect", pins(b))
    w(PINS1, mapping(0))
    shift(b, 8)
    w(PINS1, mapping(4))
    w(CMD0, SET | 3)
    record("zero-width", pins(b))

    fresh(b)
    w(SHIFT1, 1 << 18)  # left shift
    w(EXEC1, DEFAULT | INLINE | (3 << 19))
    w(CMD0, SET | 1)
    shift(b, 0xa0000000)
    record("left-data", pins(b))
    shift(b, 0x30000008)
    record("left-suppressed", pins(b))
    w(PINS1, mapping(2, side=2))
    w(EXEC1, DEFAULT | INLINE | OPTIONAL | (3 << 19))
    shift(b, 0x00000008, PUT | 0x1804)  # disabled OUT, optional side 1
    record("side-suppressed", pins(b))
    shift(b, 0xb0000000, PUT | 0x1004)  # enabled OUT, optional side 0
    record("side-priority", pins(b))

    fresh(b)
    w(CMD1, 0xe035)      # set x, 21
    w(CMD1, 0xa0f9)      # reserved MOV operation 3, X to OSR
    w(CMD1, 0xa0c7)      # mov isr, osr
    w(CMD1, PUSH)
    record("op3", r(RX1) & 0xffffffff)
    w(CMD1, 0xc00b)      # flag 3 with index bit 3 set
    w(CMD1, 0xc01b)      # same with REL on SM1
    record("irq-index", r(IRQ) & 255)


def program(b, words, start0=0, start1=1):
    for i, word in enumerate(words):
        b.write(MEM + 4 * i, word)
    b.write(CMD0, start0)
    b.write(CMD1, start1)


def running(b, record):
    """Only stable loops are read. No observation depends on Python speed."""
    w, r = b.write, b.read
    fresh(b)
    # SM0 reasserts 11 every clock. SM1 waits in a PULL between OUTs.
    w(PINS0, mapping(2, base=4, at=4))
    w(PINS1, mapping(2, base=4))
    w(EXEC0, 0)  # wrap at 0 to 0
    program(b, (SET | 3, PULL, PUT))
    w(EXEC1, (2 << 12) | (1 << 7) | STICKY | INLINE)
    w(CTRL, 0x303)
    b.pause()
    record("background", pins(b))
    for bit in range(32):
        w(EXEC1, (2 << 12) | (1 << 7) | STICKY | INLINE | (bit << 19))
        w(TX1, 1 << bit)
        b.pause()
        hit = pins(b)
        w(TX1, 0)
        b.pause()
        record("sel%02d" % bit, (hit << 16) | pins(b))
    w(TX1, 0x80000002)
    b.pause()
    w(CTRL, 1)
    b.pause()
    record("disabled", pins(b))
    w(CTRL, 3)
    b.pause()
    record("reenabled", pins(b))
    w(CTRL, 0x21)
    b.pause()
    record("restart-active", pins(b))

    # Retest the disputed instructions in a running machine. Each writes
    # once, then loops without writing while SM0 keeps asserting both bits.
    for name, lower, first, second, data in (
        ("live-set", SET, SET | 1, NOP, None),
        ("live-mov", SET, 0xe022, 0xa001, None),
        ("live-setdirs", DIR, DIR | 2, NOP, None),
        ("live-outdirs", DIR, PULL, PUTDIR | 4, 6),
        ("live-skipdirs", DIR, PULL, PUTDIR | 4, 1),
        ("live-change", SET, SET | 2, DIR | 1, None),
    ):
        fresh(b)
        w(EXEC0, 0)
        w(CLK1, 7 << 16)
        w(EXEC1, DEFAULT | STICKY | INLINE | (2 << 19))
        program(b, (lower | 3, first, second, 3))
        if data is not None:
            w(TX1, data)
        w(CTRL, 0x303)
        b.pause()
        # A hold must survive divider gaps. Flag any sampled variation.
        sample = pins(b)
        for _ in range(7):
            if pins(b) != (sample & 0xffff):
                sample |= 1 << 31
        record(name, sample | (r(PC1) << 16))

    fresh(b)
    w(EXEC0, 0)
    w(EXEC1, (1 << 12) | (1 << 7) | STICKY | INLINE | (2 << 19))
    w(SHIFT1, RIGHT | (1 << 17))
    program(b, (SET | 3, PUT))
    for name, data in (("out-stall", 6), ("out-release", 1)):
        w(TX1, data)
        w(CTRL, 3)
        b.pause()
        # A hold must survive divider gaps. Flag any sampled variation.
        sample = pins(b)
        for _ in range(7):
            if pins(b) != (sample & 0xffff):
                sample |= 1 << 31
        record(name, sample | (r(PC1) << 16))

    fresh(b)
    # Sticky SET drives 10. During WAIT, side-set alone forces bit 0.
    w(PINS1, mapping(side=2))
    w(EXEC1, DEFAULT | STICKY | OPTIONAL)
    program(b, (SET | 0, SET | 2, 0x38c4, 3))
    w(EXEC0, 0)
    w(CTRL, 0x303)
    b.pause()
    record("stall-side", pins(b))
    w(FORCE, 16)
    b.pause()
    record("after-side", pins(b))
    record("after-side-pc", r(PC1))

    # Both machines wait for flags. The injected IRQ releases SM0, which
    # releases SM1. The final latch shows who wrote last after each race.
    for delay in (0, 31):
        fresh(b)
        program(b, (0x20c4, 0xc005, NOP | 0x300, SET | 1, 4,
                    0x20c5, SET | 2, 7), 0, 5)
        w(CTRL, 0x303)
        b.pause()
        w(CMD1, 0xc004 | (delay << 8))
        b.pause()
        record("forced%02d" % delay, pins(b))
        record("done%02d" % delay, (r(PC1) << 8) | r(PC0))

    for first in (0, 1):
        fresh(b)
        program(b, (0xc003, 1, 0xc043, 3), first * 2, (1 - first) * 2)
        w(CTRL, 0x303)
        b.pause()
        record("irq-race%d" % first, r(IRQ) & 255)

    for side in ("left", "right", "early"):
        fresh(b)
        # OUT X,24 / OUT Y,16 (12 and 8 at threshold 16) / OUT ISR,8.
        direction = RIGHT if side == "right" else 1 << 18
        x, y, threshold = (12, 8, 16) if side == "early" else (24, 16, 0)
        w(SHIFT0, direction | (1 << 17) | (threshold << 25))
        program(b, (0x6020 | x, 0x6040 | y, 0x60c8, PUSH, 0xa0c1, PUSH, 0xa0c2, PUSH, 8))
        w(TX0, 0x12345678)
        w(TX0, 0x9abcdef0)
        w(CTRL, 1)
        b.pause()
        record(side + "-count", r(FLEVEL) & 255)
        for reg in ("isr", "x", "y"):
            record(side + "-" + reg, r(RX0) & 0xffffffff)


def corners(b, record):
    """Measurements outside guaranteed ranges. Keep them separate."""
    w, r = b.write, b.read
    fresh(b)
    w(SHIFT0, RIGHT | (3 << 30))
    record("double-join", r(FSTAT) & 0x01010101)
    fresh(b)
    w(PINS1, mapping(33, base=2))
    w(CMD1, 0xa00b)      # mov pins, !null
    record("out33", pins(b))
    for name, pins1, instruction in (
        ("set7", mapping(small=7), SET), ("side7", mapping(side=7), NOP),
    ):
        fresh(b)
        w(PINS1, mapping(8))
        w(CMD1, 0xa00b)
        w(PINS1, pins1)
        w(CMD1, instruction)
        record(name, pins(b))
    fresh(b)
    w(TX1, 0x33)
    w(CMD1, 0xa0e3)      # mov osr, null
    w(CMD1, 0x8081)      # nonzero PULL index
    w(CMD1, 0xa0c7)      # mov isr, osr
    w(CMD1, 0x8001)      # nonzero PUSH index
    record("indexed", (r(FLEVEL) >> 8) & 255)
    w(CMD1, PUSH)
    record("indexed-data", r(RX1) & 0xffffffff)
    fresh(b)
    w(CMD1, 0xa06b)      # later encoding for MOV PINDIRS, !NULL
    record("movdirs", pins(b))
    # GPIO31 has no pad on RP2040. Test both polarities of source 3,
    # reserved on RP2040, without relying on an external pin level.
    for polarity in (0, 1):
        fresh(b)
        w(EXEC1, DEFAULT | (31 << 24))
        w(CMD1, 0x2060 | (polarity << 7))
        record("wait-jmp%d" % polarity, r(EXEC1) >> 31)


def run_groups(mem32, board, sleep_us, groups, tag, slots, restart=0x30):
    class Port:
        def write(self, offset, value):
            mem32[0x50200000 + offset] = value & 0xffffffff

        def read(self, offset):
            return mem32[0x50200000 + offset] & 0xffffffff

        def pause(self):
            sleep_us(20)

    if "RP2040" not in board.upper():
        raise RuntimeError("RP2040 only")
    bus = Port()
    if (bus.read(INFO) != 0x200404 or bus.read(CTRL) & 15 or bus.read(FLEVEL)
            or bus.read(IRQ) or bus.read(0x12c) or bus.read(0x138)
            or bus.read(0x130) or bus.read(0x13c) or bus.read(OE)):
        raise RuntimeError("need an unused PIO0 on a fresh boot")
    for sm in range(4):
        if bus.read(EXEC0 + 24 * sm) & (STICKY | (1 << 31)):
            raise RuntimeError("pending PIO0 instruction or sticky output")
    for gpio in range(30):
        if mem32[0x40014004 + 8 * gpio] & 31 == 6:
            raise RuntimeError("a GPIO is assigned to PIO0")
    count = [0]

    def record(name, value):
        count[0] += 1
        print("%s %03d %s %08x" % (tag, count[0], name, value))

    print("%s RP2040 1" % tag)
    try:
        for group in groups:
            group(bus, record)
    finally:
        fresh(bus)
        bus.write(CTRL, restart)
        for j in range(slots):
            bus.write(MEM + 4 * j, 0)
        for reg in (PINS0, PINS1):
            bus.write(reg, 5 << 26)
    print("%s END %03d" % (tag, count[0]))


def probe(mem32, board, sleep_us):
    run_groups(mem32, board, sleep_us, (stopped, running, corners), "D3", 9)


if __name__ == "__main__":
    import machine
    import os
    import time
    probe(machine.mem32, os.uname().machine, time.sleep_us)
