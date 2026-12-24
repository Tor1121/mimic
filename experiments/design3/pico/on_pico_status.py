# SPDX-License-Identifier: Apache-2.0
"""MicroPython, RP2040 only. Use an idle PIO0 on a fresh boot.

    mpremote connect /dev/ttyACM0 run on_pico_status.py > status.txt

Replaces instruction slots 0–4, SM0 and its queues. No GPIO changes.
"""
CTRL, FSTAT, FLEVEL, TX, RX, MEM = 0, 4, 12, 16, 32, 72
CLK, EXEC, SHIFT, PC, CMD, PINS = 0xc8, 0xcc, 0xd0, 0xd4, 0xd8, 0xdc
DEFAULT, RIGHT = 0x1f000, 0xc0000
PUSH, PULL, NOP = 0x8000, 0x80a0, 0xa042
IN5, IN_NULL, TO_ISR = 0x40a8, 0x4068, 0xa0c2


def reset(b):
    w = b.write
    w(CTRL, 0x10)
    w(CLK, 1 << 16)
    w(EXEC, DEFAULT)
    w(SHIFT, RIGHT | (1 << 31))
    w(SHIFT, RIGHT)
    w(PINS, 0)


def status(b, report):
    """Sample both comparators at the same FIFO level, then use IN NULL."""
    w, r = b.write, b.read
    for rx in (0, 1):
        for level, limit in ((0, 0), (0, 1), (1, 1), (1, 2)):
            reset(b)
            w(EXEC, DEFAULT | (rx << 4) | limit)
            w(SHIFT, 1 << 19)           # IN shifts left
            w(CMD, 0xe055)              # set y, 21
            if level:
                if rx:
                    w(CMD, TO_ISR)      # mov isr, y
                    w(CMD, PUSH)
                else:
                    w(TX, 21)
            w(CMD, 0xa025)              # mov x, status
            w(CMD, TO_ISR)
            w(CMD, IN5)                 # IN source 5, 8 bits
            w(CMD, PUSH)
            w(CMD, 0xa0c1)              # mov isr, x
            w(CMD, PUSH)
            w(CMD, TO_ISR)
            w(CMD, IN_NULL)
            w(CMD, PUSH)
            if level:
                if rx:
                    r(RX)               # discard the initial word
                else:
                    w(CMD, PULL)
            name = ("rx" if rx else "tx") + "%dn%d" % (level, limit)
            report(name, r(RX), r(RX), r(RX))
    reset(b)
    w(EXEC, DEFAULT | 1)                # TX empty < 1
    w(SHIFT, (8 << 20) | (1 << 19) | (1 << 16))
    w(CMD, 0xe055)
    w(CMD, TO_ISR)
    w(CMD, IN5)
    before = r(FLEVEL) & 255
    w(CMD, PUSH)                        # guarantee one result even for a no-op
    after = r(FLEVEL) & 255
    report("count", r(RX), before, after)


def pulls(b, report):
    w, r = b.write, b.read
    for direction, flags in (("left", 1 << 18), ("right", RIGHT)):
        for name, threshold, op in (("partial", 0, PULL), ("ifempty", 0, PULL | 0x40),
                                    ("nop", 0, NOP), ("full", 8, PULL)):
            reset(b)
            w(SHIFT, flags | (threshold << 25) | (1 << 17))
            # OUT X, 8 / operation / OUT ISR, 32 / PUSH / JMP 4
            for i, word in enumerate((0x6028, op, 0x60c0, PUSH, 4)):
                w(MEM + i * 4, word)
            w(CMD, 0)
            for word in (0x11223344, 0x55667788, 0x99aabbcc):
                w(TX, word)
            w(CTRL, 1)
            b.pause()
            w(CTRL, 0)
            level = r(FLEVEL) & 255
            report(direction + "-" + name, r(RX) if level & 0xf0 else 0, level, r(PC))


def joins(b, report):
    # Inspect empty flags only. No FIFO access with the joint setting.
    for bits in range(4):
        reset(b)
        b.write(SHIFT, RIGHT | (bits << 30))
        report("join%d" % bits, b.read(FSTAT) & 0x01010101, b.read(FLEVEL) & 255, b.read(SHIFT))


def main():
    import machine
    import os
    import time

    class Port:
        def write(self, reg, value):
            machine.mem32[0x50200000 + reg] = value

        def read(self, reg):
            return machine.mem32[0x50200000 + reg] & 0xffffffff

        def pause(self):
            time.sleep_us(20)

    if "RP2040" not in os.uname().machine.upper():
        raise RuntimeError("RP2040 only")
    b = Port()
    if (b.read(0x44) != 0x200404 or b.read(CTRL) & 15 or b.read(FLEVEL)
            or b.read(0x30) or b.read(0x40) or b.read(0x12c) or b.read(0x138)
            or b.read(0x130) or b.read(0x13c)):
        raise RuntimeError("need an unused PIO0 on a fresh boot")
    for sm in range(4):
        if b.read(0xcc + 24 * sm) & 0x80020000:
            raise RuntimeError("pending PIO0 instruction or sticky output")
    for gpio in range(30):
        if machine.mem32[0x40014004 + 8 * gpio] & 31 == 6:
            raise RuntimeError("a GPIO is assigned to PIO0")
    count = [0]

    def report(name, value, aux, control):
        count[0] += 1
        print("D3S %02d %s %08x %08x %08x" % (count[0], name, value, aux, control))

    print("D3S RP2040 1")
    try:
        for group in (status, pulls, joins):
            group(b, report)
    finally:
        reset(b)
        for i in range(5):
            b.write(MEM + 4 * i, 0)
        b.write(PINS, 5 << 26)
    print("D3S END %02d" % count[0])


if __name__ == "__main__":
    main()
